const byId = (id) => document.getElementById(id);
const adminMode = document.body.dataset.mode === "admin";
const statusLine = byId("status");
let key = adminMode ? (sessionStorage.getItem("tournament-key") || "") : "";
let snapshot;
let busy = false;

function showStatus(message, error = false) {
  statusLine.textContent = message;
  statusLine.dataset.error = error;
}

async function api(path, body) {
  const headers = {};
  if (key) headers.Authorization = "Bearer " + key;
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const response = await fetch(path, { method: body ? "POST" : "GET", headers, body, cache: "no-store" });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Запрос не выполнен.");
  return data;
}

function element(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

function run(form, task) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      await task(new FormData(form));
      await refresh(true);
      showStatus("Изменения сохранены.");
    } catch (error) {
      showStatus(error.message, true);
    } finally {
      busy = false;
      button.disabled = false;
    }
  });
}

function control(label, name, value, type = "text") {
  const wrapper = element("label", label);
  const input = element("input");
  Object.assign(input, { name, value, type });
  wrapper.append(input);
  return wrapper;
}

function renderRoster() {
  const rows = Object.entries(snapshot.roster);
  const locked = snapshot.matches.length > 0;
  byId("setup").hidden = rows.length > 0;
  byId("registration").hidden = !rows.length;
  byId("planning").hidden = !rows.length || locked;
  const roster = byId("roster");
  roster.replaceChildren();
  for (const [id, person] of rows) {
    const row = element("form");
    row.className = "roster-row";
    if (locked) {
      row.append(element("span", [person.name, person.category, person.weight === null ? "" : person.weight + " кг",
        person.admitted ? "Допущен" : "Не допущен"].filter(Boolean).join(" · ")));
    } else {
      const weight = control("Вес, кг", "weight", person.weight ?? "", "number");
      Object.assign(weight.lastChild, { min: "0.1", max: "500", step: "0.01" });
      const admitted = control("Допущен", "admitted", "yes", "checkbox");
      admitted.lastChild.checked = person.admitted;
      row.append(element("strong", person.name), control("Категория", "category", person.category),
        weight, admitted, element("button", "Сохранить"));
      run(row, (data) => api("/api/admin/roster/" + id, {
        category: data.get("category"), weight: data.get("weight") ? Number(data.get("weight")) : null,
        admitted: data.has("admitted"),
      }));
    }
    roster.append(row);
  }
}

function renderSchedule() {
  const query = byId("search").value.trim().toLowerCase();
  const matches = byId("matches");
  const labels = { waiting: "Ожидает", active: "На ковре", completed: "Завершена" };
  byId("schedule").hidden = adminMode && !snapshot.matches.length;
  matches.replaceChildren();
  const mats = [...new Set(snapshot.matches.map((item) => item.mat))].sort((a, b) => a - b);
  for (const mat of mats) {
    const rows = snapshot.matches.filter((item) => item.mat === mat &&
      [item.red, item.blue, item.category, "ковёр " + mat].join(" ").toLowerCase().includes(query))
      .sort((a, b) => a.time.localeCompare(b.time));
    if (!rows.length) continue;
    const card = element("section");
    card.className = "mat";
    const heading = element("h2", "Ковёр " + mat);
    const display = element("a", "Открыть табло");
    display.href = "/display/mats/" + mat;
    card.append(heading, display);
    for (const match of rows) {
      const row = element("article");
      row.className = "match";
      row.dataset.status = match.status;
      row.append(element("small", [match.time, match.category, labels[match.status]].join(" · ")),
        element("p", match.red + " — " + match.blue));
      if (match.status === "completed") {
        const winner = { red: match.red, blue: match.blue, draw: "Ничья" }[match.winner];
        row.append(element("p", match.red_score + " : " + match.blue_score + " · " + winner));
      }
      if (adminMode && match.status === "waiting") {
        const form = element("form");
        const label = element("label", "Ковёр");
        const select = element("select");
        select.name = "mat";
        for (const target of snapshot.mats) {
          const option = element("option", String(target));
          option.value = target;
          option.selected = target === mat;
          select.append(option);
        }
        label.append(select);
        form.append(label, control("Время", "time", match.time, "time"), element("button", "Перенести"));
        run(form, (data) => api("/api/admin/matches/" + match.id + "/move",
          { mat: Number(data.get("mat")), time: data.get("time"), version: match.version }));
        row.append(form);
      }
      card.append(row);
    }
    matches.append(card);
  }
  if (!matches.children.length) matches.append(element("p", query ? "Схватки не найдены." : "Расписание ещё не опубликовано."));
}

async function refresh(force = false) {
  const next = await api(adminMode ? "/api/admin" : "/api/schedule");
  const changed = !snapshot || snapshot.revision !== next.revision;
  const editing = adminMode && document.activeElement.closest("#roster, #matches")
    && document.activeElement.matches("input, select");
  if ((force || changed) && (!editing || force)) {
    snapshot = next;
    byId("title").textContent = snapshot.name || (adminMode ? "Секретариат" : "Расписание турнира");
    if (adminMode) renderRoster();
    renderSchedule();
  }
  byId("updated").textContent = "Последнее обновление " + new Date().toLocaleTimeString("ru");
}

async function login() {
  if (!key) return;
  await refresh(true);
  sessionStorage.setItem("tournament-key", key);
  byId("login").hidden = true;
  byId("admin").hidden = false;
  byId("logout").hidden = false;
  showStatus("");
}

if (adminMode) {
  byId("login").addEventListener("submit", async (event) => {
    event.preventDefault();
    key = new FormData(event.currentTarget).get("key");
    try { await login(); } catch (error) { key = ""; showStatus(error.message, true); }
  });
  byId("logout").addEventListener("click", () => {
    sessionStorage.removeItem("tournament-key");
    location.reload();
  });
  run(byId("import"), (data) => api("/api/admin/import", data));
  run(byId("draw"), (data) => api("/api/admin/draw", { start: data.get("start"), duration: Number(data.get("duration")) }));
  byId("export").addEventListener("click", async () => {
    try {
      const response = await fetch("/api/admin/results.csv", { headers: { Authorization: "Bearer " + key } });
      if (!response.ok) throw new Error("Не удалось выгрузить результаты.");
      const url = URL.createObjectURL(await response.blob());
      const link = element("a");
      link.href = url;
      link.download = "results.csv";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      showStatus(error.message, true);
    }
  });
  login().catch((error) => { key = ""; showStatus(error.message, true); });
}
byId("search").addEventListener("input", () => { if (snapshot) renderSchedule(); });
byId("print").addEventListener("click", () => window.print());
async function poll() {
  if (!busy && (!adminMode || !byId("admin").hidden)) {
    try {
      await refresh();
      if (statusLine.dataset.connectionError === "true") showStatus("");
      statusLine.dataset.connectionError = "false";
    } catch {
      showStatus("Связь с сервером потеряна. Показаны последние полученные данные.", true);
      statusLine.dataset.connectionError = "true";
    }
  }
  setTimeout(poll, 2500);
}
poll();
