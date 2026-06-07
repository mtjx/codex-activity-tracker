const projectSearch = document.querySelector("#project-search");
const projectStats = document.querySelector("#project-stats");
const projectList = document.querySelector("#project-list");
const projectTitle = document.querySelector("#project-title");
const projectPath = document.querySelector("#project-path");
const metricEvents = document.querySelector("#metric-events");
const metricCodex = document.querySelector("#metric-codex");
const metricScans = document.querySelector("#metric-scans");
const currentState = document.querySelector("#current-state");
const projectTimeline = document.querySelector("#project-timeline");
const timelineCount = document.querySelector("#timeline-count");

let projects = [];
let selectedProjectId = "";
let searchTimer;

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function fmtDateTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function sourceLabel(value) {
  return {
    codex: "Codex",
    project: "项目扫描",
    manual: "手动记录",
  }[value] || value;
}

function renderProjectList() {
  if (!projects.length) {
    projectList.innerHTML = `<div class="empty compact">暂无项目</div>`;
    return;
  }
  projectList.innerHTML = projects
    .map((project) => {
      const selected = project.id === selectedProjectId ? "selected" : "";
      const latest = project.latest_event;
      return `
        <button class="project-item ${selected}" data-project-id="${escapeHtml(project.id)}" type="button">
          <div class="project-item-title">${escapeHtml(project.name)}</div>
          <div class="project-item-path">${escapeHtml(project.project_path)}</div>
          <div class="project-item-meta">
            <span>${project.event_count} 条</span>
            <span>${project.codex_count} 个对话</span>
            <span>${escapeHtml(fmtDateTime(project.last_seen_at))}</span>
          </div>
          ${latest ? `<div class="project-item-latest">${escapeHtml(latest.title)}</div>` : ""}
        </button>
      `;
    })
    .join("");
  projectList.querySelectorAll(".project-item").forEach((item) => {
    item.addEventListener("click", () => selectProject(item.dataset.projectId));
  });
}

function renderProjectSummary(project, events) {
  projectTitle.textContent = project.name;
  projectPath.textContent = project.project_path;
  metricEvents.textContent = project.event_count;
  metricCodex.textContent = project.codex_count;
  metricScans.textContent = project.scan_count;

  const latest = project.latest_event;
  const first = fmtDateTime(project.first_seen_at);
  const last = fmtDateTime(project.last_seen_at);
  currentState.innerHTML = `
    <div class="state-grid">
      <div>
        <label>最近进展</label>
        <strong>${latest ? escapeHtml(latest.title) : "暂无"}</strong>
      </div>
      <div>
        <label>最近更新时间</label>
        <strong>${escapeHtml(last)}</strong>
      </div>
      <div>
        <label>首次记录时间</label>
        <strong>${escapeHtml(first)}</strong>
      </div>
      <div>
        <label>来源构成</label>
        <strong>Codex ${project.codex_count} / 扫描 ${project.scan_count} / 手动 ${project.manual_count}</strong>
      </div>
    </div>
    ${latest?.summary ? `<p class="state-summary">${escapeHtml(latest.summary)}</p>` : ""}
  `;

  timelineCount.textContent = `${events.length} 条进展`;
}

function renderTimeline(events) {
  if (!events.length) {
    projectTimeline.innerHTML = `<div class="empty compact">暂无历史任务</div>`;
    return;
  }
  projectTimeline.innerHTML = events
    .map((event) => {
      const payload = event.payload ? JSON.stringify(event.payload, null, 2) : "";
      return `
        <article class="progress-item">
          <div class="progress-time">${escapeHtml(fmtDateTime(event.started_at || event.created_at))}</div>
          <div class="progress-card">
            <div class="event-head">
              <div>
                <h3>${escapeHtml(event.title)}</h3>
                <div class="meta">
                  <span class="badge">${escapeHtml(sourceLabel(event.source))}</span>
                  <span class="badge">${escapeHtml(event.event_type)}</span>
                </div>
              </div>
            </div>
            ${event.summary ? `<div class="summary">${escapeHtml(event.summary)}</div>` : ""}
            ${payload ? `<details><summary>详细数据</summary><pre class="payload">${escapeHtml(payload)}</pre></details>` : ""}
          </div>
        </article>
      `;
    })
    .join("");
}

async function selectProject(projectId) {
  selectedProjectId = projectId;
  renderProjectList();
  const res = await fetch(`/api/projects/${encodeURIComponent(projectId)}`);
  const data = await res.json();
  if (!data.project) return;
  renderProjectSummary(data.project, data.events);
  renderTimeline(data.events);
}

async function loadProjects() {
  const params = new URLSearchParams();
  if (projectSearch.value) params.set("q", projectSearch.value);
  const res = await fetch(`/api/projects?${params.toString()}`);
  const data = await res.json();
  projects = data.projects;
  projectStats.innerHTML = `
    <div>项目数：${data.project_count}</div>
    <div>识别规则：相同项目路径自动归档</div>
  `;
  if (!selectedProjectId || !projects.some((project) => project.id === selectedProjectId)) {
    selectedProjectId = projects[0]?.id || "";
  }
  renderProjectList();
  if (selectedProjectId) {
    await selectProject(selectedProjectId);
  }
}

projectSearch.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadProjects, 250);
});

loadProjects();
