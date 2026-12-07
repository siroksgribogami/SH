const byId = (id) => document.getElementById(id);
const adminMode = document.body.dataset.mode === "admin";
const statusLine = byId("status");
let key = adminMode ? (sessionStorage.getItem("tournament-key") || "") : "";
let snapshot;
let busy = false;
const dirtyForms = new WeakSet();
const assignmentDrafts = new Map();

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
  const data = await response.json().catch(() => {
    throw new Error("Сервер вернул некорректный ответ.");
  });
  if (!response.ok) throw new Error(data.error || "Запрос не выполнен.");
  return data;
}

function element(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

function run(form, task) {
  const assignment = form.dataset.assignment;
  const clearDraft = () => {
    dirtyForms.delete(form);
    if (assignment) assignmentDrafts.delete(assignment);
  };
  if (form.classList.contains("roster-row") || assignment) {
    form.addEventListener("input", () => {
      dirtyForms.add(form);
      if (assignment) assignmentDrafts.set(assignment, form);
    });
  }
  form.addEventListener("reset", () => {
    clearDraft();
    if (assignment) queueMicrotask(renderSchedule);
    if (form.classList.contains("roster-row")) queueMicrotask(renderRoster);
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    const buttons = [...form.querySelectorAll("button")];
    buttons.forEach((button) => { button.disabled = true; });
    try {
      await task(new FormData(form), event.submitter);
      clearDraft();
      await refresh(true);
      showStatus("Изменения сохранены.");
    } catch (error) {
      showStatus(error.message, true);
    } finally {
      busy = false;
      buttons.forEach((button) => { button.disabled = false; });
    }
  });
}

function control(label, name, value, type = "text") {
  const wrapper = element("label", label);
  const input = element("input");
  Object.assign(input, { name, type, defaultValue: value });
  wrapper.append(input);
  return wrapper;
}

function renderMatrix() {
  const table = element("table");
  const order = new Intl.Collator("ru", { numeric: true });
  const labels = (field) => [...new Set(snapshot.matrix.map((group) => group[field]))].sort(order.compare);
  const weights = labels("weight");
  const ages = labels("age");
  const groups = new Map();
  for (const group of snapshot.matrix) {
    const key = JSON.stringify([group.age, group.weight]);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(group);
  }
  table.createCaption().textContent = "Допущено / заявлено";
  const head = table.createTHead().insertRow();
  for (const label of ["Возраст", ...weights.map((weight) => weight === "—" ? "Весовая категория не указана" : weight)]) {
    const cell = element("th", label);
    cell.scope = "col";
    head.append(cell);
  }
  const body = table.createTBody();
  for (const age of ages) {
    const row = body.insertRow();
    const heading = element("th", age === "—" ? "Возраст не указан" : age);
    heading.scope = "row";
    row.append(heading);
    for (const weight of weights) {
      const cell = row.insertCell();
      const entries = groups.get(JSON.stringify([age, weight]));
      if (entries) {
        entries.sort((a, b) => order.compare(a.category, b.category));
        cell.append(...entries.map((group) => element("div", `${group.category} · ${group.admitted} / ${group.total}`)));
      } else {
        cell.textContent = "—";
      }
    }
  }
  byId("matrix").replaceChildren(table);
}

function renderRoster() {
  renderMatrix();
  const rows = Object.entries(snapshot.roster);
  const locked = snapshot.matches.length > 0;
  const exchange = byId("exchange-roster");
  byId("setup").hidden = rows.length > 0;
  byId("registration").hidden = !rows.length;
  byId("planning").hidden = !rows.length || locked;
  const roster = byId("roster");
  const previous = new Map([...roster.children].map((row) => [row.dataset.person, row]));
  const next = [];
  for (const [id, person] of rows) {
    const existing = previous.get(id);
    if (!locked && dirtyForms.has(existing)) {
      next.push(existing);
      continue;
    }
    const row = element("form");
    row.className = "roster-row";
    row.dataset.person = id;
    if (locked) {
      dirtyForms.delete(existing);
      row.append(element("span", [person.name, person.category, person.weight === null ? "" : person.weight + " кг",
        person.admitted ? "Допущен" : "Не допущен"].filter(Boolean).join(" · ")));
    } else {
      const weight = control("Вес, кг", "weight", person.weight ?? "", "number");
      Object.assign(weight.lastChild, { min: "0.1", max: "500", step: "0.01" });
      const age = control("Возраст", "age", person.age ?? "", "number");
      Object.assign(age.lastChild, { min: "1", max: "120" });
      const admitted = control("Допущен", "admitted", "yes", "checkbox");
      admitted.lastChild.defaultChecked = person.admitted;
      const reset = element("button", "Сбросить");
      reset.type = "reset";
      const category = control("Категория", "category", person.category);
      category.lastChild.setAttribute("list", "roster-categories");
      category.lastChild.required = true;
      row.append(element("strong", person.name), category,
        age, control("Весовая категория", "weight_group", person.weight_group ?? ""),
        weight, admitted, element("button", "Сохранить"), reset);
      run(row, (data) => api("/api/admin/roster/" + id, {
        category: data.get("category"), weight: data.get("weight") ? Number(data.get("weight")) : null,
        age: data.get("age") ? Number(data.get("age")) : null, weight_group: data.get("weight_group"),
        admitted: data.has("admitted"),
      }));
    }
    next.push(row);
  }
  roster.replaceChildren(...next);
  const categories = [...new Set(rows.map(([, person]) => person.category))].sort((a, b) => a.localeCompare(b, "ru"));
  byId("roster-categories").replaceChildren(...categories.map((name) => new Option(name, name)));
  exchange.hidden = locked || categories.length < 2;
  if (!exchange.hidden) {
    for (const select of exchange.querySelectorAll("select")) {
      const selected = select.value;
      select.replaceChildren(new Option("Выберите участника", ""),
        ...rows.map(([id, person]) => new Option(person.name + " · " + person.category, id)));
      if (snapshot.roster[selected]) select.value = selected;
    }
  }
}

function renderSchedule() {
  const query = byId("search").value.trim().toLowerCase();
  const categoryFilter = byId("category-filter");
  const selectedCategory = categoryFilter.value;
  const categories = [...new Set(snapshot.matches.map((item) => item.category))].sort((a, b) => a.localeCompare(b, "ru"));
  categoryFilter.replaceChildren(new Option("Все категории", ""), ...categories.map((name) => new Option(name, name)));
  if (categories.includes(selectedCategory)) categoryFilter.value = selectedCategory;
  const matches = byId("matches");
  const labels = { waiting: "Ожидает", active: "На ковре", completed: "Завершена" };
  byId("schedule").hidden = adminMode && !snapshot.matches.length;
  matches.replaceChildren();
  const schedule = snapshot.matches;
  const waitingSlots = new Map(schedule.filter((item) => item.status === "waiting")
    .map((item) => [`${item.mat}/${item.time}`, item]));
  for (const match of schedule) {
    if (match.status !== "waiting") {
      dirtyForms.delete(assignmentDrafts.get(match.id));
      assignmentDrafts.delete(match.id);
    }
  }
  const mats = [...new Set(snapshot.matches.map((item) => item.mat))].sort((a, b) => a - b);
  for (const mat of mats) {
    const rows = snapshot.matches.filter((item) => item.mat === mat &&
      (!categoryFilter.value || item.category === categoryFilter.value) &&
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
      row.append(element("small", [match.time, match.category, "Раунд " + match.round, labels[match.status]].join(" · ")),
        element("p", match.red + " — " + match.blue));
      if (match.status === "completed") {
        const winner = { red: match.red, blue: match.blue, draw: "Ничья" }[match.winner];
        row.append(element("p", match.red_score + " : " + match.blue_score + " · " + winner));
      }
      if (adminMode && match.status === "waiting") {
        const draft = assignmentDrafts.get(match.id);
        if (draft) {
          row.append(draft);
          card.append(row);
          continue;
        }
        const form = element("form");
        form.dataset.assignment = match.id;
        const label = element("label", "Ковёр");
        const select = element("select");
        select.name = "mat";
        for (const target of snapshot.mats) {
          const option = element("option", String(target));
          option.value = target;
          option.defaultSelected = target === mat;
          select.append(option);
        }
        label.append(select);
        const slot = control("Время", "time", match.time, "time");
        slot.lastChild.required = true;
        const swap = element("button", "Обменять места");
        const save = element("button", "Перенести");
        const findTarget = () => {
          const other = waitingSlots.get(`${select.value}/${slot.lastChild.value}`);
          return other?.id !== match.id ? other : undefined;
        };
        const updateButtons = () => {
          swap.hidden = !findTarget();
          save.hidden = !swap.hidden;
        };
        form.addEventListener("input", updateButtons);
        const reset = element("button", "Сбросить");
        reset.type = "reset";
        form.append(label, slot, save, swap, reset);
        updateButtons();
        run(form, (data, button) => {
          const other = button === swap ? findTarget() : undefined;
          return api("/api/admin/matches/" + match.id + "/move", {
            mat: Number(data.get("mat")), time: data.get("time"), version: match.version,
            ...(other && { swap_id: other.id, swap_version: other.version }),
          });
        });
        row.append(form);
      }
      card.append(row);
    }
    matches.append(card);
  }
  if (!matches.children.length) matches.append(element("p", query || categoryFilter.value ?
    "Схватки не найдены." : "Расписание ещё не опубликовано."));
}

async function refresh(force = false) {
  const next = await api(adminMode ? "/api/admin" : "/api/schedule");
  if (snapshot && next.revision < snapshot.revision) return;
  const changed = !snapshot || snapshot.revision !== next.revision;
  const editing = adminMode && document.activeElement?.matches("#roster input, #matches input, #matches select");
  if ((force || changed) && (force || (!busy && !editing))) {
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
  run(byId("exchange-roster"), async (data) => {
    if ([...byId("roster").children].some((form) => dirtyForms.has(form))) {
      throw new Error("Сохраните или сбросьте изменения в заявках перед обменом.");
    }
    await api("/api/admin/roster/exchange", { first: data.get("first"), second: data.get("second"),
      revision: snapshot.revision });
    byId("exchange-roster").reset();
  });
  run(byId("draw"), (data) => {
    if ([...byId("roster").children].some((form) => dirtyForms.has(form))) {
      throw new Error("Сохраните или сбросьте изменения в заявках перед жеребьёвкой.");
    }
    return api("/api/admin/draw", { start: data.get("start"), duration: Number(data.get("duration")) });
  });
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
byId("category-filter").addEventListener("change", () => { if (snapshot) renderSchedule(); });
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
