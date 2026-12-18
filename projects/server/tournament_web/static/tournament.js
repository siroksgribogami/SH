const byId = (id) => document.getElementById(id);
const adminMode = document.body.dataset.mode === "admin";
const pageParams = new URLSearchParams(location.search);
const requestedSection = pageParams.get("section");
const adminSection = ["competition", "draw", "schedule", "results", "documents"].includes(requestedSection)
  ? requestedSection : "participants";
if (adminMode) {
  const panel = byId("category-panel");
  byId("admin").dataset.section = adminSection;
  panel.hidden = adminSection !== "participants";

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
      if (assignment) {
        const moved = snapshot.matches.find(m => m.id === assignment);
        if (moved) return showStatus("Перенесено · ковёр " + moved.mat + " · позиция " + moved.position);
      }
      showStatus("Изменения сохранены.");
    } catch (error) {
      if (form.id === "import") byId("import-info").textContent = error.message;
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

function bindEventCalendar() {
  const field = byId("event-date"), dialog = byId("event-calendar");
  const previous = byId("calendar-prev");
  const monthFormat = new Intl.DateTimeFormat("ru", {month:"long", year:"numeric"});
  const dayFormat = new Intl.DateTimeFormat("ru", {dateStyle:"full"});
  let year, month;
  function choose(value) {
    field.value = value;
    render();
    dialog.querySelector('[aria-pressed="true"]')?.focus();
  }
  function render() {
    const first = new Date(year, month, 1);
    year = first.getFullYear();
    month = first.getMonth();
    const prefix = year + "-" + String(month + 1).padStart(2, "0");
    byId("calendar-month").textContent = monthFormat.format(first);
    previous.disabled = prefix <= field.min.slice(0, 7);
    const days = byId("calendar-days");
    days.replaceChildren(...["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"].map(day => element("span", day)));
    for (let i = 0; i < (first.getDay() + 6) % 7; i++) days.append(element("span"));
    for (let day = 1; day <= new Date(year, month + 1, 0).getDate(); day++) {
      const value = prefix + "-" + String(day).padStart(2, "0");
      const button = element("button", day);
      button.type = "button";
      button.disabled = value < field.min;
      button.setAttribute("aria-label", dayFormat.format(new Date(year, month, day)));
      button.setAttribute("aria-pressed", String(value === field.value));
      if (value === field.min) button.setAttribute("aria-current", "date");
      button.onclick = () => choose(value);
      days.append(button);
    }
  }
  function showSelectedMonth() {
    const parts = (field.value || field.min).split("-").map(Number);
    year = parts[0];
    month = parts[1] - 1;
    render();
  }
  previous.onclick = () => { month--; render(); };
  byId("calendar-next").onclick = () => { month++; render(); };
  byId("calendar-today").onclick = () => {
    field.value = field.min;
    showSelectedMonth();
    dialog.querySelector('[aria-current="date"]')?.focus();
  };
  field.addEventListener("invalid", event => {
    event.preventDefault();
    showSelectedMonth();
    dialog.querySelector("button:not(:disabled)")?.focus();
    showStatus("Выберите дату соревнования в календаре.", true);
  });
  field.form.addEventListener("reset", () => queueMicrotask(showSelectedMonth));
  showSelectedMonth();
}

function canMerge() {
  return snapshot.profile !== "full-contact" && !snapshot.published && !snapshot.matches.length;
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
  const rules = snapshot.profile === "full-contact" ? contactRules() : snapshot.catalog;
  const rule = rules.find(r => r.category === category);
  if (rule) {
    byId("matrix-sex").value = rule.sex;
    if (byId("discipline").value) byId("discipline").value = rule.discipline;
  }
  if (adminSection === "participants") renderMatrix();
  renderParticipantTable();
  const button = [...byId("matrix").querySelectorAll("button")].find(item => item.dataset.category === category);
  button?.focus({preventScroll: true});
}

function contactRules() {
  const groups = new Map();
  const ages = [7,9,11,13,15,17,20,120];
  for (const p of Object.values(snapshot.roster)) {
    const code = p.category.match(/^\s*([МЖ])(?:ФК)?\s*(?:(?:12|14|16)\s*[-–—]\s*)?(7|9|11|13|15|17|18\+|20)?(?=\s|·|$)/i);
    const sex = (code?.[1] || p.sex || "").toUpperCase()[0];
    const old = code ? Number(code[2] && code[2] !== "18+" ? code[2] : 120) :
      ages.find(n => p.age >= 6 && (p.age >= 18 ? n === 120 : p.age <= n));
    const weight = p.weight_group || p.category.match(/(?:^|\s)([+−-]?\d+(?:[.,]\d+)?\+?)\s*кг/i)?.[1];
    if (!["М","Ж"].includes(sex) || !old || !weight) continue;
    const young = old >= 20 ? 18 : old-1;
    const age = old >= 20 ? "18+" : young + "–" + old;
    groups.set(p.category,{sex,young,old,age,weight:String(weight).replace(/\s*кг$/i,"")+" кг",
      category:p.category,discipline:"Фулл-контакт"});
  }
  return [...groups.values()];
}

const sportLabel = sport => sport === "full-contact" ? "Фулл-контакт" : "Грэпплинг";
const loginSport = () => sessionStorage.getItem("turno.login.sport") === "full-contact" ? "full-contact" : "standard";

function renderMatrix(results = false) {
  const ranked = new Set(Object.keys(snapshot.places || {}));
  const select = byId(results ? "result-discipline" : "discipline");
  const current = results ? localStorage.getItem("turno.results.discipline") ?? select.value : select.value;
  const catalog = results && !Object.keys(snapshot.roster).length && !snapshot.matches.length ? [] :
    snapshot.profile === "full-contact" ? contactRules() : snapshot.catalog;
  const disciplines = [...new Set(catalog.map(c => c.discipline))];
  select.replaceChildren(new Option("Все дисциплины", ""), ...disciplines.map(value => new Option(value, value)));
  if (disciplines.includes(current)) select.value = current;
  const counts = new Map(snapshot.matrix.map(cell => [cell.category, cell.total]));
  const origin = snapshot.catalog.find(rule => rule.category === mergeSource);
  const tables = [];
  for (const [sex, title] of [["М", "Мужская"], ["Ж", "Женская"]]) {
    if (sex !== byId(results ? "result-sex" : "matrix-sex").value) continue;
    const rules = catalog.filter(c => c.sex === sex && (!select.value || c.discipline === select.value));
    if (!rules.length) continue;
    const weights = [...new Set(rules.map(c => c.weight))].sort((a, b) => parseFloat(a) - parseFloat(b) ||
      Number(a.includes("+")) - Number(b.includes("+")));
    const table = element("table");
    table.style.setProperty("--weight-columns", weights.length);
    table.style.setProperty("--wide-columns", weights.filter(weight => weight.replace(" кг", "").length > 2).length);
    table.style.width = (126 + weights.length * 28) + "px";
    table.setAttribute("aria-label", title);
    const header = table.createTHead().insertRow();
    for (const label of ["Раздел","Возраст", ...weights.map(weight => weight.replace(" кг", ""))]) {
      const cell = element("th", label);
      cell.scope = "col";
      if (!["Раздел","Возраст"].includes(label) && label.length > 2) cell.className = "wide-weight";
      header.append(cell);
    }
    const body = table.createTBody();
    const groups = new Map();
    for (const rule of rules) {
      const label = rule.discipline + " · " + rule.age;
      if (!groups.has(label)) groups.set(label, []);
      groups.get(label).push(rule);
    }
    for (const entries of [...groups.values()].sort(([a],[b]) => a.discipline.localeCompare(b.discipline) || b.young-a.young)) {
      const [{discipline, age}] = entries;
      const row = body.insertRow();
      const section = element("th",discipline === "Грэпплинг-ги" ? "Грэппл. ги" : discipline === "Фулл-контакт" ? "Фулл-к." : "Грэппл.");
      section.title = discipline;
      row.append(section);
      const groupCell = element("th", ageLabel(entries[0]).split(" · ")[0]);
      groupCell.title = age;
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
        button.textContent = total || (byId("show-zero").checked ? "0" : "");
        if (total >= 10) button.style.fontSize = total >= 100 ? "calc(var(--number) * .55)" : "calc(var(--number) * .8)";
        button.dataset.empty = String(total === 0);
        button.title = group.category + " · " + total + " чел.";
        button.setAttribute("aria-label", button.title);
        button.setAttribute("aria-pressed", String(selectedCategory === group.category));
        if (results) {
          const printed = snapshot.printed_categories?.includes(group.category);
          cell.className = ranked.has(group.category) ? printed ? "printed-result" : "ready-result" : "";
          button.disabled = !total;
          button.setAttribute("aria-pressed", String(byId("results-category").value === group.category));
          button.onclick = () => {
            byId("results-category").value = group.category;
            localStorage.setItem("turno.results.category", group.category);
            renderResults();
          };
          cell.append(button);
          continue;
        }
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
  if (!tables.length) tables.push(element("p", results && !Object.keys(snapshot.roster).length ?
    "Загрузите заявки в разделе «Соревнование»." :
    "Нет категорий для этой сводки. Проверьте пол, возраст и весовую в заявках."));
  byId(results ? "result-matrix" : "matrix").replaceChildren(...tables);
  if (results) return;
  fitMatrix();
  const merge = byId("merge-categories");
  merge.hidden = !mergeSource && !catalogNames.has(selectedCategory);
  merge.disabled = !canMerge() || (!mergeSource && (!catalogNames.has(selectedCategory) || !counts.get(selectedCategory)));
  merge.textContent = mergeSource ? "Отменить объединение" : "Объединить выбранную категорию";
}

function visibleParticipants() {
  const query = byId("participant-search").value.trim().toLocaleLowerCase("ru");
  const includeAbsent = byId("show-absent").checked;
  const missing = byId("missing-category").checked;
  return Object.entries(snapshot.roster).filter(([, person]) =>
    (includeAbsent || !person.absent) && (missing ? !person.admitted && !person.absent : !selectedCategory || person.category === selectedCategory) &&
    [person.name, person.club].join(" ").toLocaleLowerCase("ru").includes(query));
}

function lockedParticipant(person) {
  return snapshot.matches.some(match => match.category === person.category && (match.status !== "waiting" || match.locked));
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

function ageLabel(rule) {
  return rule.sex + (rule.old >= 120 ? "" : rule.old) + " · " + rule.age;
}

function renderFolders() {
  const tree = byId("folders");
  const open = new Set([...tree.querySelectorAll("details[open]")].map(d => d.dataset.name));
  const groups = new Map();
  for (const [id,p] of Object.entries(snapshot.roster)) {
    if (!groups.has(p.category)) groups.set(p.category, []);
    groups.get(p.category).push([id,p.name]);
  }
  const all = element("button","Все участники");
  all.onclick = () => selectMatrixCategory("");
  tree.replaceChildren(all);
  const rules = new Map(snapshot.catalog.map(r => [r.category,r]));
  for (const [name,people] of [...groups].sort(([a],[b]) => a.localeCompare(b,"ru",{numeric:true}))) {
    const folder = element("details");
    folder.dataset.name = name;
    folder.open = open.has(name) || selectedCategory === name;
    const rule = rules.get(name);
    const title = rule ? ageLabel(rule) + " · " + rule.weight + " · " + rule.discipline : name;
    const summary = element("summary",title + " (" + people.length + ")");
    summary.onclick = event => {
      if (folder.open) return;
      event.preventDefault();
      selectMatrixCategory(name);
    };
    folder.append(summary);
    for (const [id,person] of people) {
      const button = element("button",person);
      button.onclick = () => openParticipant(id);
      folder.append(button);
    }
    tree.append(folder);
  }
}

function renderParticipantTable() {
  const select = byId("all-participants");
  const categories = new Set(Object.values(snapshot.roster).map(person => person.category));
  if (selectedCategory) categories.add(selectedCategory);
  select.replaceChildren(new Option("Все категории", ""),
    ...[...categories].sort((a, b) => a.localeCompare(b, "ru")).map(name => new Option(name, name)));
  select.value = selectedCategory;
  renderFolders();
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
  const targetMat = byId("new-category-mat");
  targetMat.parentElement.hidden = !snapshot.published || snapshot.manual_draw;
  targetMat.replaceChildren(new Option("По расписанию",""), ...snapshot.assignable_mats.map(i => new Option("Ковёр " + i,i)));
  targetMat.disabled = locked;
  const form = byId("participant-form");
  form.dataset.person = id;
  participantRevision = snapshot.revision;
  byId("participant-name").textContent = person.name;
  for (const key of ["category", "age", "weight", "athlete_id"]) form.elements[key].value = person[key] ?? "";
  if (weightDrafts.has(id)) form.elements.weight.value = weightDrafts.get(id);
  for (const field of form.querySelectorAll("input, [type=submit], #participant-absent")) field.disabled = locked;
  byId("participant-absent").textContent = person.absent ? "Вернуть в список" : "Отметить неявку";
  byId("participant-error").textContent = locked ? "В категории есть резерв пульта, начатая или завершённая схватка." : "";
  byId("participant-dialog").showModal();
}

async function saveParticipant(absent) {
  if (busy) return;
  const form = byId("participant-form");
  const id = form.dataset.person;
  const data = new FormData(form);
  const person = snapshot.roster[id];
  const changes = absent === undefined ? {
    category: data.get("category"), new_mat: Number(data.get("new_mat")), age: data.get("age") ? Number(data.get("age")) : null,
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
  const configuring = adminSection === "competition" || (adminSection === "participants" && !people.length);
  setup.hidden = !configuring;
  const competition = byId("competition-profile");
  competition.hidden = adminSection !== "competition" || !people.length;
  byId("current-competition-sport").textContent = "Вид спорта текущего соревнования: " + sportLabel(snapshot.profile);
  byId("new-competition-sport").textContent = "Вид спорта для новых заявок: " + sportLabel(loginSport());
  const profileForm = byId("competition-profile-form");
  if (!competition.hidden && !profileForm.dataset.edited) {
    for (const field of ["name", "event_date", "city", "region"]) {
      profileForm.elements[field].value = snapshot[field] || "";
    }
    profileForm.dataset.revision = snapshot.revision;
  }
  byId("admin").dataset.section = configuring ? "competition" : adminSection;
  byId("category-panel").hidden = configuring || adminSection !== "participants";
  byId("import-title").textContent = people.length ? "Загрузить другой турнир" : "Загрузить заявки";
  byId("registration").hidden = configuring || adminSection !== "participants";
  byId("documents").hidden = adminSection !== "documents";
  byId("results").hidden = adminSection !== "results";
  byId("registration-title").textContent = snapshot.name || "Соревнование";
  byId("registration-count").textContent = "Заявок " + people.length + " · К жеребьёвке " + people.filter(p => p.admitted).length;
  for (const link of document.querySelectorAll("[data-private-nav]")) {
    link.hidden = false;
    if (link.dataset.privateNav === byId("admin").dataset.section) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  byId("planning").hidden = adminSection !== "draw";
  byId("clear-plan").hidden = !published;
  byId("draw").hidden = snapshot.legacy || Boolean(snapshot.draft?.length);
  byId("draft-plan").hidden = !snapshot.draft?.length;
  byId("mat-settings").hidden = !configuring && adminSection !== "schedule";
  byId("mat-count").elements.namedItem("count").value = snapshot.assignable_mats.length;
  for (const control of byId("mat-count").querySelectorAll("input,button")) control.disabled = snapshot.mats_locked;
  byId("codes").replaceChildren(...Object.entries(snapshot.mat_codes).map(([mat, code]) => {
    const row = element("p", "Ковёр " + mat + "  ");
    row.append(element("code", code));
    const copy = element("button", "Копировать");
    copy.type = "button";
    copy.setAttribute("aria-label", "Копировать код ковра " + mat);
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(code);
        showStatus("Код ковра " + mat + " скопирован.");
      } catch {
        const range = document.createRange();
        range.selectNodeContents(row.querySelector("code"));
        const selection = getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        showStatus("Код выделен. Нажмите Ctrl+C.");
      }
    };
    row.append(copy);
    return row;
  }));
  const known = new Set(snapshot.catalog.map(c => c.category));
  byId("roster-categories").replaceChildren(
    ...[...new Set(people.map(p => p.category))].filter(name => !known.has(name)).map(name => new Option(name,name)),
    ...snapshot.catalog.map(c => new Option(ageLabel(c) + " · " + c.discipline + " · " + c.weight, c.category)));
  const eligible = new Map();
  for (const person of people.filter(p => p.admitted)) {
    eligible.set(person.category, (eligible.get(person.category) || 0) + 1);
  }
  renderDrawPlanning(eligible);
  if (adminSection === "participants") renderMatrix();
  renderParticipantTable();
}

const drawAssignments = new Map();

function renderDrawPlanning(eligible) {
  const assigned = new Set(snapshot.assigned_categories);
  const missing = Object.values(snapshot.roster).filter(p => !p.absent && !p.admitted).length;
  const categories = [...eligible].filter(([name, count]) => count >= 2 && !assigned.has(name))
    .sort(([a], [b]) => a.localeCompare(b, "ru", {numeric: true}));
  const available = new Set(categories.map(([name]) => name));
  for (const [name, mat] of drawAssignments) {
    if (!available.has(name) || !snapshot.assignable_mats.includes(mat)) drawAssignments.delete(name);
  }
  const category = byId("draw-category"), mat = byId("draw-mat");
  const previousCategory = category.value, previousMat = mat.value;
  category.replaceChildren(new Option("Выберите категорию", ""), ...categories.filter(([name]) => !drawAssignments.has(name)).map(([name, count]) => new Option(name + " · " + count + " чел.", name)));
  if (available.has(previousCategory)) category.value = previousCategory;
  mat.replaceChildren(new Option("Выберите ковёр", ""), ...snapshot.assignable_mats.map(number => new Option("Ковёр " + number, number)));
  if (snapshot.assignable_mats.includes(Number(previousMat))) mat.value = previousMat;
  byId("add-draw-category").disabled = Boolean(missing) || !categories.length;
  byId("make-draw").disabled = Boolean(missing) || !drawAssignments.size;
  byId("draw-readiness").textContent = missing ? "Без категории: " + missing + ". Назначьте категории в разделе «Участники»." :
    categories.length ? "" : "Нет новых категорий с двумя и более участниками.";
  byId("assignments").replaceChildren(...[...drawAssignments].map(([name, mat]) => {
    const chip = element("span", name + " · ковёр " + mat);
    const remove = element("button", "×");
    remove.type = "button";
    remove.setAttribute("aria-label", "Убрать назначение: " + name);
    remove.onclick = () => { drawAssignments.delete(name); renderRoster(); };
    chip.append(remove);
    return chip;
  }));
  const draft = byId("draft-category");
  const previous = draft.value;
  const draftCategories = [...new Set((snapshot.draft || []).map(match => match.category))];
  draft.replaceChildren(...draftCategories.map(name => new Option(name, name)));
  if (draftCategories.includes(previous)) draft.value = previous;
  if (draft.value) renderBracket(draft.value, snapshot.draft, byId("draft-bracket"));
}

function renderBracket(category, source = snapshot.matches, box = byId("bracket")) {
  box.replaceChildren();
  if (!category) { box.textContent = "Выберите категорию в фильтре над сеткой."; return; }
  const matches = source.filter(m => m.category === category);
  for (const stage of new Set(matches.map(m => m.stage || "Схватки"))) {
    const group = matches.filter(m => (m.stage || "Схватки") === stage);
    box.append(element("h3",stage));
    if (box.id === "draft-bracket") {
      const list = element("ol");
      for (const m of group) {
        const label = [m.round_number ? "Круг " + m.round_number : "", "Ковёр " + m.mat, m.red + " — " + m.blue].filter(Boolean).join(" · ");
        list.append(element("li", label));
      }
      box.append(list);
    } else if (["Круг","Группа А","Группа Б"].includes(stage)) {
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
            const outcome = m[m.winner] === a ? "Победа" : "Поражение";
            cell.textContent = m.scoreless ? outcome : [red ? m.red_score : m.blue_score, red ? m.blue_score : m.red_score].join(" : ") + " · " + outcome;
          } else cell.textContent = "Ковёр " + m.mat + " · № " + m.position;
        }
      }
      box.append(table);
    } else for (const m of group) {
      const card = element("article"); card.className = "match";
      card.append(element("strong",m.red + " — " + m.blue),
        element("p",m.status === "completed" ? [m.scoreless ? m.reason : m.red_score + " : " + m.blue_score, m[m.winner] || "Ничья"].join(" · ") : "Ковёр " + m.mat + " · № " + m.position));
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
      const summary = r => [match.scoreless ? "" : r.red_score + ":" + r.blue_score, match[r.winner] || "Ничья", r.reason].filter(Boolean).join(" · ");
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
    if (!match.scoreless) form.append(control("Счёт красного", "red_score", match.red_score, "number"),
      control("Счёт синего", "blue_score", match.blue_score, "number"));
    form.append(label);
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
        await api("/api/admin/matches/" + match.id + "/correct", {...data, red_score: Number(data.red_score ?? 0),
          blue_score: Number(data.blue_score ?? 0), version: match.version});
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
  const hasTournament = Object.keys(snapshot.roster).length || snapshot.matches.length;
  byId("results-sport").textContent = (hasTournament ? "Текущее соревнование: " : "Выбрано для нового соревнования: ") +
    sportLabel(hasTournament ? snapshot.profile : loginSport());
  const select = byId("results-category");
  const previous = localStorage.getItem("turno.results.category") ?? select.value;
  const places = Object.entries(snapshot.places || {}).sort(([a], [b]) => a.localeCompare(b, "ru"));
  const categories = [...new Set([...Object.values(snapshot.roster).map(person => person.category), ...snapshot.matches.map(match => match.category), ...places.map(([name]) => name)])]
    .sort((a, b) => a.localeCompare(b, "ru"));
  select.replaceChildren(new Option("Выберите категорию", ""), ...categories.map(name => new Option(name, name)));
  if (categories.includes(previous)) select.value = previous;
  renderMatrix(true);
  const ready = Boolean(snapshot.places?.[select.value]?.length);
  const printed = snapshot.printed_categories?.includes(select.value);
  for (const id of ["print-results", "print-awards", "mark-printed"]) byId(id).disabled = !ready;
  byId("mark-printed").textContent = printed ? "Снять отметку печати" : "Отметить распечатанной";
  const selected = category => select.value === category;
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
  showTable("result-places", ["Категория", "Место", "Участник", "Грамота"],
    places.filter(([category]) => selected(category))
      .flatMap(([category, entries]) => entries.map(([place, name]) => {
        const print = element("button", "Распечатать грамоту");
        print.type = "button";
        print.onclick = () => printDiplomas(snapshot, category, {place, athlete: name});
        return [category, place, name, place <= 3 ? print : ""];
      })),
    "Итоговые места пока не определены.");
  showTable("completed-matches", ["Категория", "Ковёр", "Этап", "Красный", "Синий",
    snapshot.profile === "full-contact" ? "Основание" : "Счёт", "Победитель", "Протокол"],
    snapshot.matches.filter(match => match.status === "completed" && selected(match.category))
      .map(match => [match.category, match.mat, match.stage || match.round, match.red, match.blue,
        match.scoreless ? match.reason : match.red_score + " : " + match.blue_score, match[match.winner] || "Ничья", resultButton(match)]),
    "Завершённых схваток пока нет.");
}

function renderSchedule() {
  const eventLabel = byId("schedule-event");
  if (eventLabel && snapshot.name) {
    const date = snapshot.event_date ? " · " + snapshot.event_date.split("-").reverse().join(".") : "";
    eventLabel.lastElementChild.textContent = snapshot.name + date;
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
        status.append(document.createTextNode(" · " + (match.scoreless ? match.reason : match.red_score + " : " + match.blue_score) + " · " + outcome));
      }
      if (adminMode && match.status === "waiting" && !match.locked) {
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
        form.append(label, position, element("button", "Перенести"));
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

async function login(sport = loginSport()) {
  if (!key) return;
  sessionStorage.setItem("turno.login.sport", sport);
  await refresh(true);
  sessionStorage.setItem("tournament-key", key);
  byId("sport").value = sport;
  byId("import").elements.namedItem("profile").defaultValue = sport;
  byId("login").hidden = true;
  byId("admin").hidden = false;
  byId("logout").hidden = false;
  showStatus("");
}

if (adminMode) {
  const keyInput = byId("login-key");
  const toggleKey = byId("toggle-key");
  toggleKey.onclick = () => {
    const show = keyInput.type === "password";
    keyInput.type = show ? "text" : "password";
    toggleKey.title = show ? "Скрыть ключ" : "Показать ключ";
    toggleKey.setAttribute("aria-label", toggleKey.title);
  };
  if (adminSection === "schedule") byId("schedule-mat-codes").append(byId("mat-settings"));
  const savedSex = localStorage.getItem("turno.results.sex");
  if (["М", "Ж"].includes(savedSex)) byId("result-sex").value = savedSex;
  for (const [id, key] of [["results-category", "category"], ["result-sex", "sex"], ["result-discipline", "discipline"]]) {
    byId(id).onchange = event => {
      localStorage.setItem("turno.results." + key, event.target.value);
      if (snapshot) renderResults();
    };
  }
  byId("print-results").onclick = () => printReport(false, snapshot, byId("results-category").value);
  byId("print-awards").onclick = () => printDiplomas(snapshot, byId("results-category").value);
  byId("mark-printed").onclick = async () => {
    const category = byId("results-category").value;
    try {
      await api("/api/admin/results/printed", {category, printed: !snapshot.printed_categories?.includes(category)});
      await refresh(true);
    } catch (error) { showStatus(error.message, true); }
  };
  byId("login").addEventListener("submit", async (event) => {
    event.preventDefault();
    const errorBox = byId("login-error");
    errorBox.hidden = true;
    key = new FormData(event.currentTarget).get("key").trim();
    try {
      if (!key || /[^\x21-\x7e]/.test(key)) throw new Error("Скопируйте ключ секретариата из окна сервера.");
      const sport = byId("sport").value;
      await login(sport);
      if (keyInput.type === "text") toggleKey.click();
      keyInput.value = "";
    } catch (error) {
      key = "";
      errorBox.textContent = error instanceof TypeError ?
        "Нет связи с сервером TURNO. Запустите секретариат и откройте адрес из его окна." : error.message;
      errorBox.hidden = false;
    }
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
    const result = await api("/api/admin/import", data);
    byId("import-info").textContent = data.get("file").name + " · загружено заявок " + result.count;
    byId("participant-search").value = "";
    byId("show-absent").checked = true;
    byId("discipline").value = "";
    assignmentDrafts.clear();
    drawAssignments.clear();
    byId("assignments").replaceChildren();
    weightDrafts.clear();
    selectedCategory = "";
    mergeSource = "";
    byId("import").reset();
    byId("import").elements.namedItem("profile").value = data.get("profile");
  });
  byId("discipline").onchange = renderMatrix;
  byId("participant-search").oninput = renderParticipantTable;
  byId("show-absent").onchange = renderParticipantTable;
  byId("missing-category").onchange = renderParticipantTable;
  byId("all-participants").onchange = event => {
    mergeSource = "";
    selectMatrixCategory(event.target.value);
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
  for (const id of ["import", "competition-profile-form"]) {
    const title = byId(id).elements.namedItem("name");
    title.oninput = () => title.setCustomValidity(!title.value.trim() ? "Введите название соревнования." :
      /[\p{L}\p{N}]/u.test(title.value) ? "" : "В названии нужна хотя бы одна буква или цифра.");
  }
  bindEventCalendar();
  const competitionForm = byId("competition-profile-form");
  competitionForm.oninput = () => { competitionForm.dataset.edited = "true"; };
  competitionForm.onreset = () => {
    delete competitionForm.dataset.edited;
    queueMicrotask(renderRoster);
  };
  run(competitionForm, async data => {
    await api("/api/admin/competition", {...Object.fromEntries(data), revision: Number(competitionForm.dataset.revision)});
    delete competitionForm.dataset.edited;
  });
  run(byId("mat-count"), data => api("/api/admin/mats", {count:Number(data.get("count"))}));
  run(byId("clear-plan"), async () => {
    if (!confirm("Удалить сетки и расписание? Заявки останутся.")) return false;
    await api("/api/admin/clear-schedule", {revision:snapshot.revision});
    assignmentDrafts.clear();
    drawAssignments.clear();
    byId("assignments").replaceChildren();
  });
  run(byId("draw"), () => {
    if ([...byId("roster").children].some((form) => dirtyForms.has(form))) {
      throw new Error("Сохраните или сбросьте изменения в заявках перед жеребьёвкой.");
    }
    return api("/api/admin/draw", {assignments: Object.fromEntries(drawAssignments), revision: snapshot.revision})
      .then(result => { drawAssignments.clear(); return result; });
  });
  byId("add-draw-category").onclick = () => {
    const category = byId("draw-category"), mat = byId("draw-mat");
    if (!category.value || !mat.value) return showStatus("Выберите категорию и ковёр.", true);
    drawAssignments.set(category.value, Number(mat.value));
    category.value = "";
    renderRoster();
  };
  byId("draft-category").onchange = event => renderBracket(event.target.value, snapshot.draft, byId("draft-bracket"));
  run(byId("publish-draw"), (_, button) => api("/api/admin/draw/" + button.value, {revision: snapshot.revision}));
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


function fitMatrix() {
  const panel = byId("matrix");
  const table = panel.querySelector("table");
  if (!table || !panel.clientWidth || !panel.clientHeight) return;
  const width = panel.clientWidth-2;
  const height = panel.clientHeight-2;
  const columns = table.rows[0].cells.length - 2;
  const rowCount = table.rows.length - 1;
  const left = Math.min(140, width * 0.26);
  const cell = (width-left)/columns;
  const unit = Math.min(15, cell * .88, height/(rowCount+3) * .85);
  const head = Math.min(height*.21, unit * 3.2);
  const row = Math.min(30,(height-head-3)/rowCount);
  table.style.width = width + "px";
  table.style.setProperty("--section", left*.58 + "px");
  table.style.setProperty("--age", left*.42 + "px");
  table.style.setProperty("--head",head+"px");
  table.style.setProperty("--row",row+"px");
  table.style.setProperty("--label", Math.min(14,left/9.3,row*.78)+"px");
  table.style.setProperty("--number", unit+"px");
  table.classList.toggle("vertical",cell<32);
}

function bindPaneDivider(id, setting, firstTrack, secondTrack, slider, workspace = byId("admin")) {
  const divider = byId(id);
  const movesAcross = divider.getAttribute("aria-orientation") === "vertical";
  const min = Number(divider.getAttribute("aria-valuemin"));
  const max = Number(divider.getAttribute("aria-valuemax"));
  const initial = Number(divider.getAttribute("aria-valuenow"));
  let value;

  function resize(next, remember = false) {
    value = Math.min(max, Math.max(min, Math.round(next)));
    workspace.style.setProperty(firstTrack, value + "fr");
    workspace.style.setProperty(secondTrack, (100 - value) + "fr");
    divider.setAttribute("aria-valuenow", value);
    if (slider) slider.value = value;
    if (remember) localStorage.setItem(setting, value);
  }

  resize(Number(localStorage.getItem(setting)) || initial);
  if (slider) slider.oninput = () => resize(Number(slider.value), true);

  const position = event => movesAcross ? event.clientX : event.clientY;
  let drag;
  divider.onpointerdown = event => {
    if (!event.isPrimary || event.button !== 0) return;
    const style = getComputedStyle(workspace);
    const span = movesAcross ?
      workspace.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - divider.offsetWidth :
      workspace.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom) - divider.offsetHeight;
    if (span <= 0) return;
    drag = {id: event.pointerId, start: position(event), value, span};
    divider.focus({preventScroll: true});
    divider.setPointerCapture(event.pointerId);
    divider.classList.add("dragging");
    document.body.classList.add("resizing-panes");
    event.preventDefault();
  };
  divider.onpointermove = event => {
    if (drag?.id === event.pointerId) resize(drag.value + 100 * (position(event) - drag.start) / drag.span);
  };
  divider.onlostpointercapture = event => {
    if (drag?.id !== event.pointerId) return;
    resize(value, true);
    drag = undefined;
    divider.classList.remove("dragging");
    document.body.classList.remove("resizing-panes");
  };
  divider.onkeydown = event => {
    const backward = movesAcross ? "ArrowLeft" : "ArrowUp";
    const forward = movesAcross ? "ArrowRight" : "ArrowDown";
    const step = event.shiftKey ? 10 : 2;
    const choices = {[backward]: value - step, [forward]: value + step, Home: min, End: max};
    if (!Object.hasOwn(choices, event.key)) return;
    event.preventDefault();
    resize(choices[event.key], true);
  };
}

if (adminMode) {
  byId("matrix-settings").onclick = () => byId("view-options").showModal();
  const applyView = () => {
    byId("admin").classList.toggle("dense",byId("compact-list").checked);
    if (snapshot) renderMatrix();
  };
  for (const id of ["compact-list","show-zero","matrix-sex"]) {
    const field = byId(id);
    const setting = "turno.view." + id;
    const saved = localStorage.getItem(setting);
    const prop = field.type === "checkbox" ? "checked" : "value";
    if (saved !== null) field[prop] = prop === "checked" ? saved === "true" : saved;
    field.onchange = () => {
      localStorage.setItem(setting,String(field[prop]));
      applyView();
    };
  }
  bindPaneDivider("participant-width-divider", "turno.view.pane-width", "--category-width", "--participant-width", byId("pane-width"));
  bindPaneDivider("category-height-divider", "turno.view.tree-height", "--tree-height", "--matrix-height");
  bindPaneDivider("competition-divider", "turno.view.setup-width", "--setup-width", "--mats-width", null, byId("competition-settings"));
  applyView();
  new ResizeObserver(fitMatrix).observe(byId("matrix"));
}
