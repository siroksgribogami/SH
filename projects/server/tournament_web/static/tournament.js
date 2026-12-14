const byId = (id) => document.getElementById(id);
const adminMode = document.body.dataset.mode === "admin";
const pageParams = new URLSearchParams(location.search);
const requestedSection = pageParams.get("section");
const adminSection = ["schedule", "results", "documents"].includes(requestedSection)
  ? requestedSection : "participants";
if (adminMode) {
  const panel = byId("category-panel");
  byId("admin").dataset.section = adminSection;
  panel.hidden = adminSection !== "participants";
  panel.open = !panel.hidden && window.innerWidth >= 1480;
}
const statusLine = byId("status");
let key = adminMode ? (sessionStorage.getItem("tournament-key") || "") : "";
let snapshot;
let busy = false;
let selectedCategory = pageParams.get("category") || "";
let mergeSource = "";
let participantRevision;
let archived;
const dirtyForms = new WeakSet();
const assignmentDrafts = new Map();
const weightDrafts = new Map();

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
  if (!response.ok) throw Object.assign(new Error(data.error || "Запрос не выполнен."), {status: response.status});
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
      if (await task(new FormData(form), event.submitter) === false) return;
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

function canMerge() {
  return !snapshot.published && !snapshot.matches.length;
}

async function mergeCategories(source, target) {
  if (!source || source === target || !canMerge()) return;
  const origin = snapshot.catalog.find(rule => rule.category === source);
  const destination = snapshot.catalog.find(rule => rule.category === target);
  if (!origin || !destination || origin.sex !== destination.sex || origin.discipline !== destination.discipline) {
    showStatus("Выберите категорию того же пола и той же дисциплины.", true);
    return;
  }
  if (!confirm("Объединить «" + source + "» с «" + target + "»?")) return;
  try {
    await api("/api/admin/roster/merge", {source, target, revision: snapshot.revision});
    mergeSource = "";
    selectedCategory = target;
    await refresh(true);
    showStatus("Категории объединены.");
  } catch (error) {
    showStatus(error.message, true);
  }
}

function selectMatrixCategory(category) {
  if (adminSection !== "participants") {
    location.href = "/admin?" + new URLSearchParams({category});
    return;
  }
  selectedCategory = category;
  if (adminSection === "participants") renderMatrix();
  renderParticipantTable();
  const button = [...byId("matrix").querySelectorAll("button")].find(item => item.dataset.category === category);
  button?.focus({preventScroll: true});
}

function renderMatrix() {
  const ranked = new Set(Object.keys(snapshot.places || {}));
  const select = byId("discipline");
  const current = select.value;
  const disciplines = [...new Set(snapshot.catalog.map(c => c.discipline))];
  select.replaceChildren(new Option("Все дисциплины", ""), ...disciplines.map(value => new Option(value, value)));
  if (disciplines.includes(current)) select.value = current;
  const counts = new Map(snapshot.matrix.map(cell => [cell.category, cell.total]));
  const origin = snapshot.catalog.find(rule => rule.category === mergeSource);
  const tables = [];
  for (const [sex, title] of [["М", "Мужская"], ["Ж", "Женская"]]) {
    const rules = snapshot.catalog.filter(c => c.sex === sex && (!select.value || c.discipline === select.value));
    if (!rules.length) continue;
    const weights = [...new Set(rules.map(c => c.weight))].sort((a, b) => parseFloat(a) - parseFloat(b) ||
      Number(a.includes("+")) - Number(b.includes("+")));
    const table = element("table");
    table.style.setProperty("--weight-columns", weights.length);
    table.style.setProperty("--wide-columns", weights.filter(weight => weight.replace(" кг", "").length > 2).length);
    table.createCaption().textContent = title;
    const header = table.createTHead().insertRow();
    for (const label of ["Дисциплина / возраст", ...weights.map(weight => weight.replace(" кг", ""))]) {
      const cell = element("th", label);
      cell.scope = "col";
      if (label !== "Дисциплина / возраст" && label.length > 2) cell.className = "wide-weight";
      header.append(cell);
    }
    const body = table.createTBody();
    const groups = new Map();
    for (const rule of rules) {
      const label = rule.discipline + " · " + rule.age;
      if (!groups.has(label)) groups.set(label, []);
      groups.get(label).push(rule);
    }
    for (const entries of groups.values()) {
      const [{discipline, age}] = entries;
      const row = body.insertRow();
      const groupCell = element("th", discipline + " " + age);
      groupCell.scope = "row";
      row.append(groupCell);
      const byWeight = new Map(entries.map(group => [group.weight, group]));
      for (const weight of weights) {
        const cell = row.insertCell();
        const group = byWeight.get(weight);
        if (!group) {
          cell.className = "matrix-unavailable";
          cell.setAttribute("aria-label", "Вес не предусмотрен");
          continue;
        }
        const total = counts.get(group.category) || 0;
        const button = element("button");
        button.type = "button";
        button.dataset.category = group.category;
        cell.classList.toggle("ranked-category", ranked.has(group.category));
        button.textContent = total || "";
        button.dataset.empty = String(total === 0);
        button.title = group.category + " · " + total + " чел.";
        button.setAttribute("aria-label", button.title);
        button.setAttribute("aria-pressed", String(selectedCategory === group.category));
        if (origin && group.category !== mergeSource && group.sex === origin.sex && group.discipline === origin.discipline) {
          button.dataset.mergeTarget = "true";
        }
        button.draggable = total > 0 && canMerge();
        button.ondragstart = event => {
          event.dataTransfer.setData("text/plain", group.category);
          event.dataTransfer.effectAllowed = "move";
        };
        button.ondragover = event => {
          if (!canMerge()) return;
          event.preventDefault();
          event.dataTransfer.dropEffect = "move";
        };
        button.ondrop = event => {
          event.preventDefault();
          mergeCategories(event.dataTransfer.getData("text/plain"), group.category);
        };
        button.onclick = () => {
          if (mergeSource && mergeSource !== group.category) {
            mergeCategories(mergeSource, group.category);
            return;
          }
          mergeSource = "";
          selectMatrixCategory(group.category);
        };
        cell.append(button);
      }
    }
    tables.push(table);
  }
  const catalogNames = new Set(snapshot.catalog.map(rule => rule.category));
  const other = [...new Set(Object.values(snapshot.roster).map(person => person.category))]
    .filter(category => !catalogNames.has(category));
  if (other.length) {
    const section = element("section");
    section.className = "imported-categories";
    section.append(element("h3", "Категории из файла заявок"));
    for (const category of other) {
      const total = snapshot.matrix.filter(cell => cell.category === category).reduce((sum, cell) => sum + cell.total, 0);
      const button = element("button", category + " · " + total);
      button.type = "button";
      button.dataset.category = category;
      button.setAttribute("aria-pressed", String(selectedCategory === category));
      button.onclick = () => {
        mergeSource = "";
        selectMatrixCategory(category);
      };
      section.append(button);
    }
    tables.push(section);
  }
  byId("matrix").replaceChildren(...tables);
  const merge = byId("merge-categories");
  merge.disabled = !canMerge() || (!mergeSource && (!catalogNames.has(selectedCategory) || !counts.get(selectedCategory)));
  merge.textContent = mergeSource ? "Отменить объединение" : "Объединить выбранную категорию";
}

function visibleParticipants() {
  const query = byId("participant-search").value.trim().toLocaleLowerCase("ru");
  const includeAbsent = byId("show-absent").checked;
  return Object.entries(snapshot.roster).filter(([, person]) =>
    (includeAbsent || !person.absent) && (!selectedCategory || person.category === selectedCategory) &&
    [person.name, person.club].join(" ").toLocaleLowerCase("ru").includes(query));
}

function lockedParticipant(person) {
  return snapshot.legacy || snapshot.matches.some(match => match.category === person.category && match.status !== "waiting");
}

async function saveInlineWeight(id, weight) {
  if (busy) return;
  const person = snapshot.roster[id];
  busy = true;
  try {
    await api("/api/admin/roster/" + id, {...person, weight, revision: snapshot.revision});
    weightDrafts.delete(id);
    await refresh(true);
    showStatus("Фактический вес сохранён.");
  } catch (error) {
    showStatus(error.message, true);
  } finally {
    busy = false;
    renderParticipantTable();
  }
}

function renderParticipantTable() {
  const select = byId("all-participants");
  const categories = new Set(Object.values(snapshot.roster).map(person => person.category));
  if (selectedCategory) categories.add(selectedCategory);
  select.replaceChildren(new Option("Все категории", ""),
    ...[...categories].sort((a, b) => a.localeCompare(b, "ru")).map(name => new Option(name, name)));
  select.value = selectedCategory;
  const entries = visibleParticipants();
  byId("participant-category").textContent = (selectedCategory || "Все категории") + " · " + entries.length + " чел.";
  const rows = entries.map(([id, person]) => {
    const row = element("tr");
    const button = element("button", person.name);
    button.type = "button";
    button.className = "participant-link";
    button.onclick = () => openParticipant(id);
    row.insertCell().append(button);
    for (const value of [person.club, person.category, person.age, person.registered_weight]) {
      row.insertCell().textContent = value ?? "—";
    }
    const weightCell = row.insertCell();
    row.insertCell().textContent = person.absent ? "Неявка" : person.admitted ? "" : "Нужна категория";
    if (person.absent || lockedParticipant(person)) {
      weightCell.textContent = person.weight ?? "—";
      return row;
    }
    const weight = element("input");
    Object.assign(weight, {type: "number", min: "0.1", max: "500", step: "any",
      value: weightDrafts.get(id) ?? person.weight ?? "", placeholder: "кг"});
    weight.setAttribute("aria-label", "Фактический вес · " + person.name);
    weight.title = "Нажмите Enter, чтобы сохранить вес";
    weight.oninput = () => weightDrafts.set(id, weight.value);
    weight.onkeydown = event => {
      if (event.key === "Enter") {
        event.preventDefault();
        if (weight.reportValidity()) saveInlineWeight(id, weight.value ? Number(weight.value) : null);
      }
    };
    weightCell.append(weight);
    return row;
  });
  if (!rows.length) {
    const empty = element("tr");
    const cell = empty.insertCell();
    cell.colSpan = 7;
    cell.textContent = "Участников нет.";
    rows.push(empty);
  }
  const labels = Array.from(byId("participants").tHead.rows[0].cells, cell => cell.textContent);
  for (const row of rows) {
    for (const cell of row.cells) cell.dataset.label = labels[cell.cellIndex];
  }
  byId("roster").replaceChildren(...rows);
}

function openParticipant(id) {
  const person = snapshot.roster[id];
  const locked = lockedParticipant(person);
  const form = byId("participant-form");
  form.dataset.person = id;
  participantRevision = snapshot.revision;
  byId("participant-name").textContent = person.name;
  for (const key of ["category", "age", "weight", "athlete_id"]) form.elements[key].value = person[key] ?? "";
  if (weightDrafts.has(id)) form.elements.weight.value = weightDrafts.get(id);
  for (const field of form.querySelectorAll("input, [type=submit], #participant-absent")) field.disabled = locked;
  byId("participant-absent").textContent = person.absent ? "Вернуть в список" : "Отметить неявку";
  byId("participant-error").textContent = locked ? "Схватки в категории уже начались." : "";
  byId("participant-dialog").showModal();
}

async function saveParticipant(absent) {
  if (busy) return;
  const form = byId("participant-form");
  const id = form.dataset.person;
  const data = new FormData(form);
  const person = snapshot.roster[id];
  const changes = absent === undefined ? {
    category: data.get("category"), age: data.get("age") ? Number(data.get("age")) : null,
    weight: data.get("weight") ? Number(data.get("weight")) : null,
    athlete_id: data.get("athlete_id"), absent: person.absent === true,
  } : {...person, absent};
  busy = true;
  try {
    await api("/api/admin/roster/" + id, {...changes, revision: participantRevision});
    weightDrafts.delete(id);
    byId("participant-dialog").close();
    await refresh(true);
    showStatus("Изменения сохранены.");
  } catch (error) {
    byId("participant-error").textContent = error.message;
  } finally {
    busy = false;
  }
}

function renderRoster() {
  const people = Object.values(snapshot.roster);
  const published = snapshot.published || snapshot.matches.length > 0;
  if (typeof reportCategories === "function") reportCategories();
  const setup = byId("setup");
  setup.hidden = adminSection !== "participants";
  if (setup.dataset.hasRoster !== String(Boolean(people.length))) {
    setup.dataset.hasRoster = String(Boolean(people.length));
    setup.open = !people.length;
  }
  byId("import-title").textContent = people.length ? "Загрузить другой турнир" : "Загрузить заявки";
  byId("registration").hidden = adminSection !== "participants";
  byId("documents").hidden = adminSection !== "documents";
  byId("results").hidden = adminSection !== "results";
  byId("registration-title").textContent = "Соревнования";
  byId("registration-count").textContent = "Заявок " + people.length + " · К жеребьёвке " + people.filter(p => p.admitted).length;
  for (const link of document.querySelectorAll("[data-private-nav]")) {
    link.hidden = false;
    if (link.dataset.privateNav === adminSection) link.setAttribute("aria-current", "page");
  }
  byId("planning").hidden = adminSection !== "schedule" || published;
  byId("roster-categories").replaceChildren(...snapshot.catalog.map(c => new Option(c.category, c.category)));
  const eligible = new Map();
  for (const person of people.filter(p => p.admitted)) {
    eligible.set(person.category, (eligible.get(person.category) || 0) + 1);
  }
  const ready = [...eligible.values()].some(count => count >= 2);
  byId("draw").querySelector("button").disabled = !ready;
  byId("draw-readiness").textContent = ready ? "После публикации схватки появятся в очередях судейских пультов." :
    "Для жеребьёвки нужны минимум два участника одной категории.";
  if (adminSection === "participants") renderMatrix();
  renderParticipantTable();
}

function renderBracket(category) {
  const box = byId("bracket");
  box.replaceChildren();
  if (!category) { box.textContent = "Выберите категорию в фильтре над сеткой."; return; }
  const matches = snapshot.matches.filter(m => m.category === category);
  for (const stage of new Set(matches.map(m => m.stage || "Схватки"))) {
    const group = matches.filter(m => (m.stage || "Схватки") === stage);
    box.append(element("h3",stage));
    if (["Круг","Группа А","Группа Б"].includes(stage)) {
      const names = [...new Set(group.flatMap(m => [m.red,m.blue]))];
      const table = element("table");
      const head = table.createTHead().insertRow();
      ["Участник", ...names].forEach(n => head.append(element("th", n)));
      const body = table.createTBody();
      for (const a of names) {
        const row = body.insertRow();
        row.append(element("th",a));
        for (const b of names) {
          const m = group.find(m => (m.red === a && m.blue === b) || (m.red === b && m.blue === a));
          const cell = row.insertCell();
          if (!m) cell.textContent = "—";
          else if (m.status === "completed") {
            const red = m.red === a;
            cell.textContent = [red ? m.red_score : m.blue_score, red ? m.blue_score : m.red_score].join(" : ") + (m[m.winner] === a ? " · Победа" : " · Поражение");
          } else cell.textContent = "Ковёр " + m.mat + " · № " + m.position;
        }
      }
      box.append(table);
    } else for (const m of group) {
      const card = element("article"); card.className = "match";
      card.append(element("strong",m.red + " — " + m.blue),
        element("p",m.status === "completed" ? m.red_score + " : " + m.blue_score + " · " + (m[m.winner] || "Ничья") : "Ковёр " + m.mat + " · № " + m.position));
      box.append(card);
    }
  }
}

function resultButton(match) {
  const button = element("button", "Открыть");
  button.onclick = () => {
    const dialog = element("dialog");
    const form = element("form");
    form.append(element("h3", match.red + " — " + match.blue));
    for (const e of match.score_events || []) {
      form.append(element("div", "Период " + e.period + " · " + Math.floor(e.remaining / 60) + ":" +
        String(e.remaining % 60).padStart(2, "0") + " · " + e.red + " : " + e.blue));
    }
    for (const c of match.corrections || []) {
      const summary = r => [r.red_score + ":" + r.blue_score, match[r.winner] || "Ничья", r.reason].join(" · ");
      form.append(element("p", c.at + " · " + c.author + " · " + c.comment + " · " + summary(c.before) + " → " + summary(c.after)));
    }
    const winner = element("select");
    winner.name = "winner";
    for (const side of match.reasons ? ["red", "blue"] : ["red", "blue", "draw"]) {
      winner.add(new Option(match[side] || "Ничья", side));
    }
    winner.value = match.winner;
    const label = element("label", "Победитель");
    label.append(winner);
    form.append(control("Счёт красного", "red_score", match.red_score, "number"),
      control("Счёт синего", "blue_score", match.blue_score, "number"), label);
    if (match.reasons) {
      const reasons = element("select");
      reasons.name = "reason";
      for (const reason of match.reasons) reasons.add(new Option(reason, reason));
      reasons.value = match.reason;
      const reasonLabel = element("label", "Основание победы");
      reasonLabel.append(reasons);
      form.append(reasonLabel);
    } else form.append(control("Основание победы", "reason", match.reason));
    form.append(control("Кто исправляет", "author", ""), control("Причина исправления", "comment", ""));
    for (const input of form.querySelectorAll("input")) input.required = true;
    const message = element("p");
    const save = element("button", "Исправить результат и пересчитать сетку");
    const close = element("button", "Закрыть");
    close.type = "button";
    close.onclick = () => dialog.close();
    form.append(save, close, message);
    form.onsubmit = async event => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(form));
      save.disabled = true;
      try {
        await api("/api/admin/matches/" + match.id + "/correct", {...data, red_score: Number(data.red_score),
          blue_score: Number(data.blue_score), version: match.version});
        dialog.close();
        await refresh(true);
      } catch (error) { message.textContent = error.message; }
      finally { save.disabled = false; }
    };
    dialog.append(form);
    document.body.append(dialog);
    dialog.onclose = () => dialog.remove();
    dialog.showModal();
  };
  return button;
}

function renderResults() {
  const select = byId("results-category");
  const previous = select.value;
  const places = Object.entries(snapshot.places || {}).sort(([a], [b]) => a.localeCompare(b, "ru"));
  const categories = [...new Set([...snapshot.matches.map(match => match.category), ...places.map(([name]) => name)])]
    .sort((a, b) => a.localeCompare(b, "ru"));
  select.replaceChildren(new Option("Все категории", ""), ...categories.map(name => new Option(name, name)));
  if (categories.includes(previous)) select.value = previous;
  const selected = category => !select.value || category === select.value;
  const showTable = (id, columns, rows, empty) => {
    const box = byId(id);
    if (!rows.length) {
      box.replaceChildren(element("p", empty));
      return;
    }
    const table = element("table");
    const header = table.createTHead().insertRow();
    for (const label of columns) {
      const heading = element("th", label);
      heading.scope = "col";
      header.append(heading);
    }
    const body = table.createTBody();
    for (const values of rows) {
      const row = body.insertRow();
      for (const value of values) {
        const cell = row.insertCell();
        cell.dataset.label = columns[cell.cellIndex];
        cell.append(value instanceof Node ? value : String(value));
      }
    }
    box.replaceChildren(table);
  };
  showTable("result-places", ["Категория", "Место", "Участник"],
    places.filter(([category]) => selected(category))
      .flatMap(([category, entries]) => entries.map(([place, name]) => [category, place, name])),
    "Итоговые места пока не определены.");
  showTable("completed-matches", ["Категория", "Ковёр", "Этап", "Красный", "Синий", "Счёт", "Победитель", "Протокол"],
    snapshot.matches.filter(match => match.status === "completed" && selected(match.category))
      .map(match => [match.category, match.mat, match.stage || match.round, match.red, match.blue,
        match.red_score + " : " + match.blue_score, match[match.winner] || "Ничья", resultButton(match)]),
    "Завершённых схваток пока нет.");
}

function renderSchedule() {
  const eventLabel = byId("schedule-event");
  if (eventLabel && snapshot.name) {
    eventLabel.lastElementChild.textContent = snapshot.name;
    eventLabel.hidden = false;
  }
  const query = byId("search").value.trim().toLowerCase();
  const categoryFilter = byId("category-filter");
  const selectedCategory = categoryFilter.value;
  const categories = [...new Set(snapshot.matches.map((item) => item.category))].sort((a, b) => a.localeCompare(b, "ru"));
  categoryFilter.replaceChildren(new Option("Все категории", ""), ...categories.map((name) => new Option(name, name)));
  if (categories.includes(selectedCategory)) categoryFilter.value = selectedCategory;
  renderBracket(categoryFilter.value);
  const matches = byId("matches");
  const labels = { waiting: "Ожидает", active: "На ковре", completed: "Завершена" };
  byId("schedule").hidden = adminMode && adminSection !== "schedule";
  matches.replaceChildren();
  const schedule = snapshot.matches;
  for (const match of schedule) {
    if (match.status !== "waiting") {
      dirtyForms.delete(assignmentDrafts.get(match.id));
      assignmentDrafts.delete(match.id);
    }
  }
  const mats = snapshot.mats || [...new Set(snapshot.matches.map(item => item.mat))].sort((a, b) => a - b);
  const matFilter = byId("mat-filter");
  const selectedMat = matFilter.value;
  matFilter.replaceChildren(new Option("Все ковры", ""), ...mats.map(mat => new Option("Ковёр " + mat, mat)));
  if (mats.map(String).includes(selectedMat)) matFilter.value = selectedMat;
  const visible = (item) => (!matFilter.value || String(item.mat) === matFilter.value) &&
    (!categoryFilter.value || item.category === categoryFilter.value) &&
    [item.red, item.blue, item.category, "ковёр " + item.mat].join(" ").toLowerCase().includes(query);
  const columns = mats.filter(mat => !matFilter.value || String(mat) === matFilter.value);
  const positions = new Map();
  for (const match of schedule.filter(visible)) {
    if (!positions.has(match.position)) positions.set(match.position, new Map());
    positions.get(match.position).set(match.mat, match);
  }
  const table = element("table");
  table.className = "schedule-grid";
  const header = table.createTHead().insertRow();
  const number = element("th", "№");
  number.scope = "col";
  header.append(number);
  for (const mat of columns) {
    const heading = element("th");
    heading.dataset.mat = mat;
    heading.scope = "col";
    const display = element("a", "Открыть табло");
    display.href = "/display/mats/" + mat;
    display.target = "mat-display-" + mat;
    display.rel = "noopener";
    display.setAttribute("aria-label", "Открыть табло ковра " + mat);
    display.title = display.getAttribute("aria-label");
    display.innerHTML = '<svg class="sched-icon" aria-hidden="true"><use href="#si-mat"/></svg>';
    display.append(document.createTextNode("Ковёр " + mat));
    display.insertAdjacentHTML("beforeend", '<svg class="sched-icon" aria-hidden="true"><use href="#si-external"/></svg>');
    heading.append(display);
    header.append(heading);
  }
  const body = table.createTBody();
  for (const position of [...positions.keys()].sort((a, b) => a - b)) {
    const row = body.insertRow();
    const index = element("th", position);
    index.scope = "row";
    row.append(index);
    for (const mat of columns) {
      const bout = row.insertCell();
      const match = positions.get(position).get(mat);
      if (!match) continue;
      bout.dataset.status = match.status;
      const category = element("div", [match.category, match.stage || match.round].filter(Boolean).join(" · "));
      category.className = "bout-category";
      bout.append(category);
      for (const side of ["red", "blue"]) {
        const corner = element("div");
        corner.className = "bout-corner";
        corner.dataset.side = side;
        corner.title = side === "red" ? "Красный угол" : "Синий угол";
        const winner = match.status === "completed" && match.winner === side;
        corner.append(element(winner ? "strong" : "span", match[side]));
        bout.append(corner);
      }
      const status = element("div");
      status.className = "bout-state";
      const actions = element("div");
      actions.className = "bout-actions";
      actions.append(status);
      bout.append(actions);
      status.append(element("strong", labels[match.status]));
      if (match.status === "completed") {
        const outcome = match.winner === "red" ? "Победа красного" :
          match.winner === "blue" ? "Победа синего" : "Ничья";
        status.append(document.createTextNode(" · " + match.red_score + " : " + match.blue_score + " · " + outcome));
      }
      if (adminMode && match.status === "waiting") {
        const draft = assignmentDrafts.get(match.id);
        if (draft) {
          actions.append(draft);
          continue;
        }
        const form = element("form");
        form.dataset.assignment = match.id;
        const label = element("label", "Ковёр");
        const select = element("select");
        select.name = "mat";
        for (const target of snapshot.assignable_mats || mats) {
          const option = new Option(String(target), target, target === mat, target === mat);
          select.append(option);
        }
        label.append(select);
        const position = control("Поз.", "position", match.position, "number");
        const positionInput = position.lastChild;
        positionInput.min = 1;
        positionInput.required = true;
        positionInput.title = "Номер в очереди";
        const updatePosition = () => {
          const target = Number(select.value);
          positionInput.max = schedule.filter(item => item.mat === target && item.id !== match.id).length + 1;
          positionInput.value = target === mat ? match.position : positionInput.max;
        };
        updatePosition();
        select.onchange = updatePosition;
        const revision = snapshot.revision;
        const reset = element("button", "Сбросить");
        reset.type = "reset";
        form.append(label, position, element("button", "Перенести"), reset);
        run(form, data => api("/api/admin/matches/" + match.id + "/move", {
          mat: Number(data.get("mat")), position: Number(data.get("position")),
          version: match.version, revision,
        }));
        actions.append(form);
      }
    }
  }
  if (!positions.size) {
    const empty = body.insertRow().insertCell();
    empty.colSpan = columns.length + 1;
    empty.textContent = query || categoryFilter.value || matFilter.value ?
      "Схватки по этим фильтрам не найдены." : "Расписание ещё не опубликовано.";
  }
  matches.append(table);
}

async function refresh(force = false) {
  const next = await api(adminMode ? "/api/admin" : "/api/schedule");
  if (adminMode) {
    byId("original-json").hidden = !(archived || next).has_original;
    const health = byId("mat-health");
    health.hidden = false;
    const mats = Object.entries(next.connected || {}).map(([mat, connected]) => {
      const locked = next.matches.filter(m => String(m.mat) === mat && m.locked).length;
      return "Ковёр " + mat + (connected ? " · на связи" : " · нет сигнала") +
        (locked ? " · резерв " + locked : "");
    });
    health.textContent = [...mats, next.backup_status].filter(Boolean).join("   |   ");
  }
  if (snapshot && next.revision < snapshot.revision) return;
  const changed = !snapshot || snapshot.revision !== next.revision;
  const editing = adminMode && document.activeElement?.matches("#roster input, #matches input, #matches select");
  if ((force || changed) && (force || (!busy && !editing))) {
    snapshot = next;
    byId("title").textContent = snapshot.name || (adminMode ? "Секретариат" : "Расписание турнира");
    if (adminMode) {
      renderRoster();
      if (adminSection === "results") renderResults();
    }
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
  byId("results-category").onchange = () => { if (snapshot) renderResults(); };
  byId("login").addEventListener("submit", async (event) => {
    event.preventDefault();
    key = new FormData(event.currentTarget).get("key");
    try { await login(); } catch (error) { key = ""; showStatus(error.message, true); }
  });
  byId("logout").addEventListener("click", () => {
    sessionStorage.removeItem("tournament-key");
    location.reload();
  });
  run(byId("import"), async data => {
    if (Object.keys(snapshot.roster).length || snapshot.matches.length) {
      if (!confirm("Загрузить другой турнир? Текущий турнир и его результаты сохранятся в архиве.")) return false;
      data.set("replace_revision", String(snapshot.revision));
    }
    await api("/api/admin/import", data);
    weightDrafts.clear();
    selectedCategory = "";
    mergeSource = "";
    byId("import").reset();
  });
  byId("discipline").onchange = renderMatrix;
  byId("participant-search").oninput = renderParticipantTable;
  byId("show-absent").onchange = renderParticipantTable;
  byId("all-participants").onchange = event => {
    selectedCategory = event.target.value;
    mergeSource = "";
    renderMatrix();
    renderParticipantTable();
  };
  byId("merge-categories").onclick = () => {
    mergeSource = mergeSource ? "" : selectedCategory;
    const origin = snapshot.catalog.find(rule => rule.category === mergeSource);
    if (origin && byId("discipline").value && byId("discipline").value !== origin.discipline) {
      byId("discipline").value = origin.discipline;
    }
    renderMatrix();
    showStatus(mergeSource ? "Выберите подсвеченную категорию, в которую нужно перенести участников." : "");
  };
  byId("participant-form").onsubmit = event => { event.preventDefault(); saveParticipant(); };
  byId("participant-absent").onclick = () => {
    const person = snapshot.roster[byId("participant-form").dataset.person];
    if (person.absent || confirm("Отметить неявку участника на взвешивание?")) saveParticipant(!person.absent);
  };
  byId("participant-cancel").onclick = () => byId("participant-dialog").close();
  run(byId("draw"), () => {
    if ([...byId("roster").children].some((form) => dirtyForms.has(form))) {
      throw new Error("Сохраните или сбросьте изменения в заявках перед жеребьёвкой.");
    }
    return api("/api/admin/draw", {});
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
  login().catch(error => {
    key = "";
    if (error.status === 401) {
      sessionStorage.removeItem("tournament-key");
      showStatus("Введите новый ключ секретариата из окна сервера.");
    } else {
      showStatus(error.message, true);
    }
  });
}
byId("search").addEventListener("input", () => { if (snapshot) renderSchedule(); });
byId("mat-filter").addEventListener("change", () => { if (snapshot) renderSchedule(); });
byId("category-filter").addEventListener("change", () => { if (snapshot) renderSchedule(); });
byId("print").addEventListener("click", () => window.print());
async function poll() {
  if (!busy && (!adminMode || !byId("admin").hidden)) {
    try {
      await refresh();
      if (statusLine.dataset.connectionError === "true") showStatus("");
      statusLine.dataset.connectionError = "false";
    } catch {
      byId("mat-health").hidden = true;
      showStatus("Связь с сервером потеряна. Показаны последние полученные данные.", true);
      statusLine.dataset.connectionError = "true";
    }
  }
  setTimeout(poll, 2500);
}
poll();

if (adminMode) byId("backup-preview").onchange = async event => {
  const restore = byId("restore-copy");
  restore.disabled = true;
  const file = event.target.files[0];
  if (!file) return;
  const data = new FormData();
  data.append("file", file);
  const output = byId("backup-summary");
  try {
    const s = await api("/api/admin/backup/preview", data);
    if (event.target.files[0] !== file) return;
    const revision = snapshot.revision;
    restore.disabled = false;
    restore.onclick = async () => {
      if (!confirm("Заменить текущий турнир и весь архив копией «" + (s.name || file.name) +
          "»? Перед заменой сервер сохранит текущую базу. Остановите работу пультов.")) return;
      restore.disabled = true;
      data.set("revision", revision);
      try {
        await api("/api/admin/restore", data);
        location.reload();
      } catch (error) {
        output.textContent = error.message;
        restore.disabled = false;
      }
    };
    output.textContent = (s.name || "Пустой турнир") + " · участников: " + s.people +
      " · завершено: " + s.completed + " · в архиве: " + s.archived +
      " · на коврах: " + (s.active.join(", ") || "нет");
  } catch (error) { output.textContent = error.message; }
};
