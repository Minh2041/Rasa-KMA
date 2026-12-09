const element = (id) => document.getElementById(id);
const notice = element("notice");
const category = element("category");
const jobList = element("job-list");
const log = element("job-log");
const jobButtons = [...document.querySelectorAll("[data-job]")];
const jobNames = { train: "Huấn luyện Rasa", index: "Lập chỉ mục RAG" };
const statuses = { running: "Đang chạy", succeeded: "Hoàn tất", failed: "Thất bại" };
let timer;

async function api(url, options = {}) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) {
    const detail = typeof payload.detail === "string" ? payload.detail : "Kiểm tra lại dữ liệu đã nhập.";
    throw new Error(detail);
  }
  return payload;
}

function message(text, error = false) {
  notice.hidden = false;
  notice.dataset.error = error;
  notice.textContent = text;
}

function showRecords(id, entries) {
  element(id).replaceChildren(...entries.map((entry) => {
    const item = document.createElement("li");
    item.textContent = entry;
    return item;
  }));
}

function setJobs(jobs, selected) {
  jobList.replaceChildren(...jobs.map((job) => new Option(
    `${jobNames[job.kind]} · ${statuses[job.status]}`, job.id
  )));
  if (jobs.some((job) => job.id === selected)) jobList.value = selected;
  jobList.hidden = !jobs.length;
  element("job-label").hidden = !jobs.length;
  jobButtons.forEach((button) => { button.disabled = jobs.some((job) => job.status === "running"); });
}

async function refresh(selected = jobList.value) {
  const state = await api("/api/state");
  const currentCategory = category.value;
  category.replaceChildren(...Object.entries(state.categories).map(([value, name]) => new Option(name, value)));
  if (Object.hasOwn(state.categories, currentCategory)) category.value = currentCategory;

  element("intent-options").replaceChildren(...state.intents.map((intent) => new Option(intent)));
  element("file-count").textContent = `${state.files.length} tệp`;
  element("edit-count").textContent = `${state.edits.length} intent đã bổ sung`;
  showRecords("files", state.files.map((file) => `${file.category} · ${file.name}`));
  showRecords("edits", state.edits.map((edit) =>
    `${edit.intent} · ${edit.examples.length} câu mẫu · ${edit.responses.length} câu trả lời`));
  setJobs(state.jobs, selected);
}

async function poll() {
  clearTimeout(timer);
  const selected = jobList.value;
  if (!selected) return;
  let running = true;
  try {
    const job = await api(`/api/jobs/${selected}`);
    if (jobList.value !== selected) return;
    element("job-status").textContent = statuses[job.status];
    element("job-message").textContent = job.message;
    log.hidden = !job.log;
    const following = log.scrollHeight - log.clientHeight - log.scrollTop < 35;
    log.textContent = job.log;
    if (following) log.scrollTop = log.scrollHeight;
    running = job.status === "running";
    if (!running) await refresh(selected);
  } catch (error) {
    message(error.message, true);
  }
  if (running && jobList.value === selected) timer = setTimeout(poll, 2500);
}

function handleForm(id, submit) {
  const form = element(id);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector('[type="submit"]');
    button.disabled = true;
    try {
      await submit();
      form.reset();
      element("intent").dispatchEvent(new Event("input"));
      await refresh();
    } catch (error) {
      message(error.message, true);
    } finally {
      button.disabled = false;
    }
  });
}

handleForm("upload", async () => {
  const file = element("file").files[0];
  const query = new URLSearchParams({ name: file.name, category: category.value });
  await api(`/api/documents?${query}`, { method: "PUT", headers: { "X-KMA-Admin": "1" }, body: file });
  message("Đã lưu tài liệu. Chọn Tạo lại chỉ mục để RAG sử dụng tệp mới.");
});

handleForm("intent-form", async () => {
  const result = await api("/api/training-data", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-KMA-Admin": "1" },
    body: JSON.stringify({
      intent: element("intent").value,
      examples: element("examples").value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean),
      response: element("response").value
    })
  });
  message(`Đã lưu ${result.intent}. Chọn Huấn luyện Rasa để tạo model mới.`);
});

element("intent").addEventListener("input", (event) => {
  const value = event.target.value.trim();
  element("utter").textContent = value ? `Câu trả lời: utter_${value}` : "Câu trả lời sẽ được gắn với intent.";
});
jobList.addEventListener("change", poll);

for (const button of jobButtons) {
  button.addEventListener("click", async () => {
    jobButtons.forEach((item) => { item.disabled = true; });
    try {
      const job = await api(`/api/jobs/${button.dataset.job}`, {
        method: "POST", headers: { "X-KMA-Admin": "1" }
      });
      await refresh(job.id);
      await poll();
    } catch (error) {
      message(error.message, true);
      await refresh().catch(() => {});
    }
  });
}

refresh().then(poll).catch((error) => message(error.message, true));
