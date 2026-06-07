const calendar = document.querySelector("#calendar");
const weekdayRow = document.querySelector("#weekday-row");
const search = document.querySelector("#search");
const source = document.querySelector("#source");
const refresh = document.querySelector("#refresh");
const statsBox = document.querySelector("#stats");
const importCodex = document.querySelector("#import-codex");
const scanForm = document.querySelector("#scan-form");
const prevMonth = document.querySelector("#prev-month");
const nextMonth = document.querySelector("#next-month");
const monthTitle = document.querySelector("#month-title");
const monthSubtitle = document.querySelector("#month-subtitle");
const selectedDateTitle = document.querySelector("#selected-date-title");
const selectedDateSubtitle = document.querySelector("#selected-date-subtitle");
const dayEvents = document.querySelector("#day-events");

const weekdays = ["一", "二", "三", "四", "五", "六", "日"];
const today = new Date();
let currentYear = today.getFullYear();
let currentMonth = today.getMonth();
let selectedDate = toDateKey(today);
let calendarDays = new Map();
let searchTimer;

function toDateKey(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function fmtTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function fmtFullDate(dateKey) {
  const date = new Date(`${dateKey}T00:00:00`);
  return date.toLocaleDateString("zh-CN", {
    year: "numeric",
    month: "long",
    day: "numeric",
    weekday: "long",
  });
}

function sourceLabel(value) {
  return {
    codex: "Codex",
    project: "项目",
    manual: "手动",
  }[value] || value;
}

async function loadStats() {
  const res = await fetch("/api/stats");
  const data = await res.json();
  const sourceText = data.by_source
    .map((x) => `${sourceLabel(x.source)}: ${x.count}`)
    .join("<br>");
  statsBox.innerHTML = `
    <div>总记录：${data.total_events}</div>
    <div>${sourceText || "暂无来源数据"}</div>
    <div title="${escapeHtml(data.db_path)}">数据库：data/tracker.sqlite</div>
  `;
}

function calendarRange(year, monthIndex) {
  const first = new Date(year, monthIndex, 1);
  const firstOffset = (first.getDay() + 6) % 7;
  const start = new Date(year, monthIndex, 1 - firstOffset);
  const days = [];
  for (let i = 0; i < 42; i += 1) {
    const date = new Date(start);
    date.setDate(start.getDate() + i);
    days.push(date);
  }
  return days;
}

function renderWeekdays() {
  weekdayRow.innerHTML = weekdays.map((day) => `<div>${day}</div>`).join("");
}

function renderCalendar() {
  const days = calendarRange(currentYear, currentMonth);
  const monthName = new Date(currentYear, currentMonth, 1).toLocaleDateString("zh-CN", {
    year: "numeric",
    month: "long",
  });
  const total = [...calendarDays.values()].reduce((sum, day) => sum + day.count, 0);
  monthTitle.textContent = monthName;
  monthSubtitle.textContent = `${total} 条记录`;

  calendar.innerHTML = days
    .map((date) => {
      const key = toDateKey(date);
      const dayData = calendarDays.get(key);
      const inMonth = date.getMonth() === currentMonth;
      const isToday = key === toDateKey(today);
      const isSelected = key === selectedDate;
      const classes = [
        "day-cell",
        inMonth ? "" : "muted-day",
        isToday ? "today" : "",
        isSelected ? "selected" : "",
        dayData ? "has-events" : "",
      ]
        .filter(Boolean)
        .join(" ");
      const items = dayData?.items || [];
      const remaining = dayData && dayData.count > items.length ? dayData.count - items.length : 0;
      return `
        <button class="${classes}" data-date="${key}" type="button">
          <div class="day-top">
            <span class="day-number">${date.getDate()}</span>
            ${dayData ? `<span class="day-count">${dayData.count}</span>` : ""}
          </div>
          <div class="day-summary">
            ${items
              .map(
                (item) => `
                  <div class="mini-task">
                    <span class="mini-source ${escapeHtml(item.source)}">${escapeHtml(sourceLabel(item.source))}</span>
                    <span>${escapeHtml(item.title)}</span>
                  </div>
                `,
              )
              .join("")}
            ${remaining ? `<div class="more">另有 ${remaining} 条</div>` : ""}
          </div>
        </button>
      `;
    })
    .join("");

  calendar.querySelectorAll(".day-cell").forEach((cell) => {
    cell.addEventListener("click", () => selectDate(cell.dataset.date));
  });
}

async function loadCalendar() {
  const params = new URLSearchParams({
    year: String(currentYear),
    month: String(currentMonth + 1),
  });
  if (search.value) params.set("q", search.value);
  if (source.value) params.set("source", source.value);
  const res = await fetch(`/api/calendar?${params.toString()}`);
  const data = await res.json();
  calendarDays = new Map(data.days.map((day) => [day.date, day]));
  renderCalendar();
  await loadDayEvents(selectedDate);
}

async function loadDayEvents(dateKey) {
  const params = new URLSearchParams({ date: dateKey, limit: "200" });
  if (search.value) params.set("q", search.value);
  if (source.value) params.set("source", source.value);
  const res = await fetch(`/api/events?${params.toString()}`);
  const data = await res.json();
  const count = data.events.length;
  selectedDateTitle.textContent = fmtFullDate(dateKey);
  selectedDateSubtitle.textContent = count ? `${count} 条任务记录` : "当天暂无记录";
  if (!count) {
    dayEvents.innerHTML = `<div class="empty compact">当天暂无记录</div>`;
    return;
  }
  dayEvents.innerHTML = data.events
    .map((event) => {
      const payload = event.payload ? JSON.stringify(event.payload, null, 2) : "";
      return `
        <article class="event">
          <div class="event-head">
            <div>
              <h3>${escapeHtml(event.title)}</h3>
              <div class="meta">
                <span class="badge">${escapeHtml(sourceLabel(event.source))}</span>
                <span class="badge">${escapeHtml(event.event_type)}</span>
                <span>${escapeHtml(fmtTime(event.started_at || event.created_at))}</span>
                ${event.project_path ? `<span title="${escapeHtml(event.project_path)}">${escapeHtml(event.project_path)}</span>` : ""}
              </div>
            </div>
          </div>
          ${event.summary ? `<div class="summary">${escapeHtml(event.summary)}</div>` : ""}
          ${payload ? `<details><summary>详细数据</summary><pre class="payload">${escapeHtml(payload)}</pre></details>` : ""}
        </article>
      `;
    })
    .join("");
}

async function selectDate(dateKey) {
  selectedDate = dateKey;
  renderCalendar();
  await loadDayEvents(dateKey);
}

async function reload() {
  await Promise.all([loadStats(), loadCalendar()]);
}

search.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(reload, 250);
});

source.addEventListener("change", reload);
refresh.addEventListener("click", reload);

prevMonth.addEventListener("click", () => {
  currentMonth -= 1;
  if (currentMonth < 0) {
    currentMonth = 11;
    currentYear -= 1;
  }
  selectedDate = toDateKey(new Date(currentYear, currentMonth, 1));
  reload();
});

nextMonth.addEventListener("click", () => {
  currentMonth += 1;
  if (currentMonth > 11) {
    currentMonth = 0;
    currentYear += 1;
  }
  selectedDate = toDateKey(new Date(currentYear, currentMonth, 1));
  reload();
});

importCodex.addEventListener("click", async () => {
  importCodex.disabled = true;
  importCodex.textContent = "导入中...";
  await fetch("/api/import/codex", { method: "POST" });
  importCodex.textContent = "导入 Codex 会话";
  importCodex.disabled = false;
  await reload();
});

scanForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const body = new FormData(scanForm);
  await fetch("/api/scan/project", { method: "POST", body });
  await reload();
});

renderWeekdays();
reload();
