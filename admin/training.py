import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import yaml
from fastapi import HTTPException
from pydantic import BaseModel, Field

from kma_paths import ADMIN_DATA, ROOT

EDITS = ADMIN_DATA / "training.json"
INTENT_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}(?:/[a-z][a-z0-9_]{0,63})?")
RESERVED = {"restart", "back", "session_start", "nlu_fallback"}


class TrainingEdit(BaseModel):
    intent: str = Field(min_length=1, max_length=129)
    examples: list[str] = Field(default_factory=list, max_length=100)
    response: str = Field(default="", max_length=4000)


def write_atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = path.parent / os.path.basename(stream.name)
        try:
            stream.write(content.encode("utf-8"))
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_edits():
    return json.loads(EDITS.read_text(encoding="utf-8")) if EDITS.is_file() else {}


def project_data():
    domain = yaml.safe_load((ROOT / "domain.yml").read_text(encoding="utf-8"))
    labels = set()
    for path in (ROOT / "data").rglob("*.yml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        labels.update(entry["intent"] for entry in data.get("nlu", []) if "intent" in entry)
    return domain, labels


def add_edit(edit):
    name = edit.intent.strip()
    if not INTENT_NAME.fullmatch(name):
        raise HTTPException(422, "Dùng chữ thường, số, dấu gạch dưới hoặc nhóm/chủ_đề.")
    examples = list(dict.fromkeys(example.strip() for example in edit.examples if example.strip()))
    if any(len(example) > 500 or len(example.splitlines()) != 1 for example in examples):
        raise HTTPException(422, "Mỗi câu mẫu phải nằm trên một dòng và dài tối đa 500 ký tự.")
    response = edit.response.strip()
    if not examples and not response:
        raise HTTPException(422, "Nhập câu mẫu hoặc câu trả lời.")
    domain, labels = project_data()
    edits = read_edits()
    domains = {intent if isinstance(intent, str) else next(iter(intent)) for intent in domain["intents"]}
    parent, slash, _ = name.partition("/")
    utter = f"utter_{name}"
    if slash:
        config = yaml.safe_load((ROOT / "config.yml").read_text(encoding="utf-8"))
        groups = {node.get("retrieval_intent") for node in config["pipeline"]
                  if node["name"] == "ResponseSelector"}
        if parent not in groups or parent not in domains:
            raise HTTPException(422, "Chọn nhóm FAQ hiện có để thêm chủ đề.")
    elif name in domains or name in RESERVED:
        if name not in labels or (response and utter not in domain["responses"]):
            raise HTTPException(422, "Intent này không có câu trả lời trực tiếp để bổ sung.")
    if name not in edits and name not in labels and (len(examples) < 2 or not response):
        raise HTTPException(422, "Intent mới cần ít nhất hai câu mẫu và một câu trả lời.")

    current = edits.setdefault(name, {"examples": [], "responses": []})
    current["examples"] = list(dict.fromkeys(current["examples"] + examples))
    if response and response not in current["responses"]:
        current["responses"].append(response)
    write_atomic(EDITS, json.dumps(edits, ensure_ascii=False, indent=2))
    return {"intent": name, "utter": utter, **current}


def write_training_snapshot(folder):
    domain, labels = project_data()
    edits = read_edits()
    data = folder / "data"
    shutil.copytree(ROOT / "data", data)
    nlu = []
    rules = []
    for name, edit in edits.items():
        utter = f"utter_{name}"
        if edit["examples"]:
            nlu.append({"intent": name, "examples": "\n".join(f"- {item}" for item in edit["examples"])})
        if edit["responses"]:
            domain["responses"].setdefault(utter, []).extend({"text": text} for text in edit["responses"])
        if name not in labels and "/" not in name:
            domain["intents"].append(name)
            rules.append({"rule": f"Admin response for {name}", "steps": [{"intent": name}, {"action": utter}]})
    for path, value in (
        (data / "admin_nlu.yml", {"version": "3.1", "nlu": nlu}),
        (data / "admin_rules.yml", {"version": "3.1", "rules": rules}),
        (folder / "domain.yml", domain),
    ):
        path.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return data, folder / "domain.yml"


def train(job_dir, run):
    scripts = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    python = ROOT / ".venv" / scripts
    if not python.is_file():
        raise RuntimeError("Chưa cài môi trường .venv của Rasa.")
    data, domain = write_training_snapshot(job_dir)
    command = [str(python), "-m", "rasa"]
    sources = ["--data", str(data), "--domain", str(domain)]
    run(command + ["data", "validate"] + sources)
    models = ROOT / "models"
    models.mkdir(exist_ok=True)
    # Keep the previously working model available until training succeeds.
    with tempfile.TemporaryDirectory(prefix=".admin-", dir=models) as directory:
        run(command + ["train", "--fixed-model-name", "kma", "--out", directory] + sources)
        os.replace(Path(directory) / "kma.tar.gz", models / "kma.tar.gz")
    return "Đã cập nhật models/kma.tar.gz. Khởi động lại Rasa để dùng model mới."
