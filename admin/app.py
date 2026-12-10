import asyncio
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from uuid import uuid4

import portalocker
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from admin.training import TrainingEdit, add_edit, project_data, read_edits, train, write_atomic
from kma_paths import ACTIVE_INDEX, ADMIN_DATA, KNOWLEDGE, ROOT

STATIC = Path(__file__).with_name("static")
MAX_UPLOAD = 25 * 1024 * 1024
FILE_TYPES = {".pdf", ".txt"}
WINDOWS_DEVICE = re.compile(r"^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])$", re.I)
guard = Lock()
jobs = {}
active_job = None


@asynccontextmanager
async def lifespan(app):
    ADMIN_DATA.mkdir(exist_ok=True)
    with portalocker.Lock(ADMIN_DATA / "admin.lock", timeout=0, fail_when_locked=True):
        app.state.executor = ThreadPoolExecutor(max_workers=1)
        try:
            yield
        finally:
            await asyncio.to_thread(app.state.executor.shutdown)


app = FastAPI(title="Rasa-KMA Admin", lifespan=lifespan)


@app.middleware("http")
async def local_access(request, call_next):
    host = request.url.hostname
    if host not in {"127.0.0.1", "localhost", "::1"}:
        return JSONResponse({"detail": "Mở giao diện qua localhost."}, status_code=403)
    return await call_next(request)


def require_admin(x_kma_admin: str | None = Header(default=None)):
    if x_kma_admin != "1":
        raise HTTPException(403, "Gửi tiêu đề X-KMA-Admin với giá trị 1.")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")


def categories():
    return {"": "Chung", **{path.name: path.name for path in sorted(KNOWLEDGE.iterdir())
                            if path.is_dir() and not path.is_symlink() and not path.name.startswith(".")}}


@app.get("/api/state")
def state():
    _, labels = project_data()
    groups = categories()
    edits = read_edits()
    files = []
    for key in groups:
        folder = KNOWLEDGE / key
        for path in sorted(folder.iterdir()):
            if path.is_file() and not path.is_symlink() and path.suffix.lower() in FILE_TYPES:
                files.append({"name": path.name, "category": groups[key]})
    with guard:
        return {
            "categories": groups,
            "files": files,
            "intents": sorted(labels | edits.keys()),
            "edits": [{"intent": name, **value} for name, value in edits.items()],
            "jobs": [dict(job) for job in list(jobs.values())[-10:][::-1]],
        }


@app.put(
    "/api/documents",
    status_code=201,
    dependencies=[Depends(require_admin)],
    openapi_extra={"requestBody": {"required": True, "content": {
        "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
    }}},
)
async def upload_document(request: Request, name: str, category: str = ""):
    if category not in categories():
        raise HTTPException(422, "Nhóm tài liệu không hợp lệ.")
    path = Path(name)
    if (
        not name.strip() or len(name) > 180 or name != name.strip() or name.startswith(".")
        or re.search(r'[<>:"/\\|?*\x00-\x1f\x7f]', name)
        or WINDOWS_DEVICE.fullmatch(name.split(".")[0].rstrip())
        or path.suffix.lower() not in FILE_TYPES
    ):
        raise HTTPException(422, "Chọn tệp PDF hoặc TXT với tên hợp lệ.")
    folder = KNOWLEDGE / category
    destination = folder / name
    temporary = None
    size = 0
    try:
        # Stage outside knowledge so indexing never reads an incomplete upload.
        with tempfile.NamedTemporaryFile(dir=ADMIN_DATA, delete=False) as stream:
            temporary = Path(stream.name)
            async for block in request.stream():
                size += len(block)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, "Tệp vượt quá 25 MiB.")
                stream.write(block)
        if not size:
            raise HTTPException(422, "Tệp rỗng.")
        with guard:
            if active_job and jobs[active_job]["kind"] == "index":
                raise HTTPException(409, "Đợi lập chỉ mục xong rồi tải lại.")
            if any(item.name.casefold() == name.casefold() for item in folder.iterdir()):
                raise HTTPException(409, "Tên tệp đã tồn tại trong nhóm này.")
            os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {"name": name, "category": categories()[category]}


@app.post("/api/training-data", status_code=201, dependencies=[Depends(require_admin)])
def save_training_data(edit: TrainingEdit):
    with guard:
        if active_job and jobs[active_job]["kind"] == "train":
            raise HTTPException(409, "Đợi huấn luyện xong rồi bổ sung dữ liệu.")
        return add_edit(edit)


def rebuild_index(job_dir, run):
    index = ADMIN_DATA / "indexes" / job_dir.name
    index.parent.mkdir(exist_ok=True)
    run([sys.executable, "rag_kma.py", "rebuild-index"], {"KMA_RAG_DB_DIR": str(index)})
    write_atomic(ACTIVE_INDEX, index.name)
    return "Đã tạo chỉ mục mới. Khởi động lại phiên chat để dùng dữ liệu mới."


def run_job(job):
    global active_job
    job_dir = ADMIN_DATA / "jobs" / job["id"]
    try:
        job_dir.mkdir(parents=True)
        with (job_dir / "output.log").open("ab", buffering=0) as log:
            def run(command, env=None):
                subprocess.run(
                    command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                    env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
                         **(env or {})},
                    check=True,
                )

            task = train if job["kind"] == "train" else rebuild_index
            message = task(job_dir, run)
        status = "succeeded"
    except subprocess.CalledProcessError as error:
        status, message = "failed", f"Tiến trình thoát với mã {error.returncode}. Xem nhật ký."
    except Exception as error:
        status, message = "failed", str(error)

    with guard:
        job.update(status=status, message=message)
        active_job = None


def start_job(kind):
    global active_job
    with guard:
        if active_job:
            raise HTTPException(409, "Đang có tác vụ khác chạy.")
        job = {"id": uuid4().hex, "kind": kind, "status": "running", "message": "Đang xử lý…"}
        jobs[job["id"]] = job
        active_job = job["id"]
        app.state.executor.submit(run_job, job)
        return dict(job)


@app.post("/api/jobs/train", status_code=202, dependencies=[Depends(require_admin)])
def start_training():
    return start_job("train")


@app.post("/api/jobs/index", status_code=202, dependencies=[Depends(require_admin)])
def start_indexing():
    return start_job("index")


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    with guard:
        if job_id not in jobs:
            raise HTTPException(404, "Không tìm thấy tác vụ.")
        result = dict(jobs[job_id])
    log = ADMIN_DATA / "jobs" / job_id / "output.log"
    if log.exists():
        with log.open("rb") as stream:
            size = stream.seek(0, os.SEEK_END)
            stream.seek(max(0, size - 16000))
            result["log"] = stream.read(16000).decode("utf-8", errors="replace")
    else:
        result["log"] = ""
    return result

# Supervisor Windows cho start_kma.py --web.
import socket
from urllib.request import urlopen
runtime = None

def rasa_online():
    try:
        with urlopen("http://127.0.0.1:5005/webhooks/rest/", timeout=1) as response:
            return response.status == 200
    except OSError:
        return False

@app.get("/api/runtime")
def runtime_status():
    online = rasa_online()
    with guard:
        starting = runtime is not None and runtime.poll() is None
    return {"status": "Đang chạy" if online else "Đang khởi động" if starting else "Đã dừng"}

@app.post("/api/runtime", dependencies=[Depends(require_admin)])
def restart_runtime():
    global runtime
    with guard:
        if active_job:
            raise HTTPException(409, "Đợi tác vụ hiện tại hoàn tất.")
        if runtime is not None and runtime.poll() is None:
            subprocess.run(["taskkill", "/PID", str(runtime.pid), "/T", "/F"], check=True)
            runtime.wait(timeout=10)
        for port in (5005, 5055, 8001):
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1", port)) == 0:
                    raise HTTPException(409, f"Cổng {port} đang có dịch vụ khác. Dừng phiên chạy tay trước.")
        with (ADMIN_DATA / "runtime.log").open("ab") as log:
            runtime = subprocess.Popen([sys.executable, "start_kma.py", "--web"], cwd=ROOT,
                                       stdout=log, stderr=subprocess.STDOUT)
        return {"status": "Đang khởi động"}

