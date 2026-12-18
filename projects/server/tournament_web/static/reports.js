function reportAge(person,state) {
  const rule = state.catalog?.find(r => r.category === person.category);
  if (rule) return rule.age;
  const match = person.category.match(/(?:^|\D)(6[–-]7|8[–-]9|10[–-]11|12[–-]13|14[–-]15|16[–-]17|18[–-]20|20\+)/);
  if (match) return match[1].replace("-", "–");
  const age = Number(person.age);
  if (age >= 6 && age < 18) return (age-age%2) + "–" + (age-age%2+1);
  return age >= 20 ? "20+" : age >= 18 ? "18–20" : "Без возраста";
}

function reportCategories() {
  const select = byId("report-category");
  const prior = select.value;
  const state = archived || snapshot;
  byId("original-json").hidden = !state.has_original;
  const ages = byId("age-filter");
  const selectedAge = ages.value;
  const options = [...new Set(Object.values(state.roster).map(p => reportAge(p,state)))].sort((a,b) => a.localeCompare(b,"ru",{numeric:true}));
  ages.replaceChildren(new Option("Все возрасты",""), ...options.map(a => new Option(a,a)));
  if (options.includes(selectedAge)) ages.value = selectedAge;
  const names = new Set([...Object.values(state.roster).map(p => p.category), ...Object.keys(state.places || {})]);
  select.replaceChildren(new Option("Все категории", ""), ...[...names].sort().map(n => new Option(n, n)));
  if (names.has(prior)) select.value = prior;
}

function printReport(weighing, state = archived || snapshot, category = byId("report-category").value) {
  const paper = byId("paper");
  if (!weighing && !category) return showStatus("Выберите категорию для печати результатов.", true);
  const rows = weighing ? Object.values(state.roster) : state.matches.filter(m => m.status === "completed");
  const age = weighing && byId("age-filter").value;
  const selected = rows.filter(r => (!category || r.category === category) && (!age || reportAge(r,state) === age));
  if (!selected.length) return showStatus("Для выбранного документа пока нет записей.", true);
  paper.replaceChildren();
  paper.classList.toggle("weigh-sheet", weighing);
  if (weighing) {
    const printed = new Intl.DateTimeFormat("ru-RU", {dateStyle:"short", timeStyle:"short"}).format(new Date());
    paper.append(element("h2", state.name + " · Ведомость взвешивания"));
    paper.append(element("p", [state.event_date?.split("-").reverse().join("."), "Печать " + printed].filter(Boolean).join(" · ")));
  }
  for (const name of [...new Set(selected.map(r => r.category))].sort((a,b) => a.localeCompare(b,"ru",{numeric:true}))) {
    const page = element("section");
    if (weighing) {
      page.className = "weigh-group";
      page.append(element("h3",name));
    } else page.append(element("h1", state.name), element("h2", weighing ? "Ведомость взвешивания" : "Протокол результатов схваток"),
      element("h3", name));
    const table = element("table");
    const header = table.createTHead().insertRow();
    const columns = weighing ? ["ФИО", "Возраст", "Заявленный вес, кг", "Явка", "Вес после взвешивания, кг"] :
      ["Ковёр", "Этап", "Красный", "Синий", "Счёт", "Победитель", "Основание"];
    columns.forEach(c => header.append(element("th", c)));
    const body = table.createTBody();
    const group = selected.filter(r => r.category === name);
    if (weighing) group.sort((a,b) => a.name.localeCompare(b.name, "ru"));
    group.forEach(r => {
      const row = body.insertRow();
      const values = weighing ? [r.name, r.age, r.registered_weight, r.absent ? "Неявка" : r.checked_at || r.weight != null ? "Явка" : "", r.weight] :
        [r.mat, r.stage || r.round, r.red, r.blue, r.scoreless ? "" : r.red_score + " : " + r.blue_score, r[r.winner] || "Ничья", r.reason];
      values.forEach(v => { row.insertCell().textContent = v ?? ""; });
      if (!weighing && r.score_events?.length) {
        const cell = body.insertRow().insertCell();
        cell.colSpan = columns.length;
        cell.textContent = "Ход счёта: " + r.score_events.map(e =>
          "П" + e.period + " " + Math.floor(e.remaining / 60) + ":" +
          String(e.remaining % 60).padStart(2, "0") + " — " + e.red + ":" + e.blue).join(" · ");
      }
    });
    page.append(table);
    if (!weighing && state.places?.[name]) {
      page.append(element("h3", "Итоговые места"));
      for (const [place, athlete] of state.places[name]) page.append(element("div",place + " место · " + athlete));
    }
    if (!weighing) page.append(element("p", "Главный секретарь __________________"));
    paper.append(page);
  }
  printPaper();
}

function printPaper() {
  document.body.classList.add("printing-report");
  try { window.print(); } finally { document.body.classList.remove("printing-report"); }
}

function printDiplomas(state = archived || snapshot, category = byId("report-category").value, recipient = null) {
  byId("paper").classList.remove("weigh-sheet");
  if (!category) return showStatus("Выберите категорию для печати грамот.", true);
  const pages = [];
  const places = Object.entries(state.places || {}).sort(([a], [b]) => a.localeCompare(b, "ru"));
  for (const [name, entries] of places) {
    if (category && name !== category) continue;
    for (const [place, athlete] of entries) {
      if (place < 1 || place > 3 || (recipient && (recipient.place !== place || recipient.athlete !== athlete))) continue;
      const page = element("section");
      page.className = "diploma";
      page.append(element("p", "НАГРАЖДАЕТСЯ"), element("h2", athlete),
        element("p", "за " + ["", "I", "II", "III"][place] + " место"),
        element("p", (name.split(" · ").includes("Ж") ? "победила в " : name.split(" · ").includes("М") ? "победил в " : "в ") + state.name),
        element("p", "в категории «" + name + "»"));
      const location = element("footer");
      const city = state.city ? (/^г\./i.test(state.city) ? state.city : "г. " + state.city) : "";
      location.append(element("div", [city, state.region ? "регион " + state.region : ""].filter(Boolean).join(" · ")),
        element("div", state.event_date?.split("-").reverse().join(".") || ""));
      page.append(location);
      pages.push(page);
    }
  }
  if (!pages.length) return showStatus("Для выбранных категорий пока нет призовых мест.", true);
  byId("paper").replaceChildren(...pages);
  showStatus("");
  printPaper();
}

if (adminMode) {
  if (snapshot) reportCategories();
  function downloadRounds(category, archive, format = 'pdf') {
    const params = new URLSearchParams({category, archive});
    return download("/api/admin/rounds." + format + "?" + params, (category || "Все категории") + " — сетки по кругам." + format);
  }
  byId("round-word").onclick = () => downloadRounds(byId("report-category").value, byId("report-source").value, "docx");
  byId("bracket-word").onclick = () => downloadRounds(byId("category-filter").value, "", "docx");
  byId("round-sheets").onclick = () => downloadRounds(byId("report-category").value, byId("report-source").value);
  byId("bracket-pdf").onclick = () => downloadRounds(byId("category-filter").value, "");
  byId("weigh-sheet").onclick = () => printReport(true);
  byId("result-sheet").onclick = () => printReport(false);
  byId("diplomas").onclick = () => printDiplomas();
  byId("report-source").onfocus = async () => {
    try {
      const list = await api("/api/admin/archive");
      const select = byId("report-source"), old = select.value;
      select.replaceChildren(new Option("Текущий турнир",""), ...list.map(a => new Option(a.name, a.id)));
      select.value = old;
    } catch (error) { showStatus(error.message,true); }
  };
  let sourceRequest = 0;
  byId("report-source").onchange = async event => {
    const request = ++sourceRequest;
    const source = event.target.value;
    const buttons = ["weigh-sheet", "result-sheet", "round-sheets", "round-word", "diplomas"].map(byId);
    buttons.forEach(button => { button.disabled = true; });
    try {
      const state = source ? await api("/api/admin/archive/" + source) : null;
      if (request === sourceRequest) archived = state;
    } catch (error) {
      if (request === sourceRequest) {
        event.target.value = "";
        archived = null;
        showStatus(error.message, true);
      }
    } finally {
      if (request === sourceRequest) {
        reportCategories();
        buttons.forEach(button => { button.disabled = false; });
      }
    }
  };
  byId("archive-close").onclick = async () => {
    if (!confirm("Завершить текущий турнир и сохранить в архив?")) return;
    try { await api("/api/admin/archive", {revision:snapshot.revision}); await refresh(true); }
    catch (error) { showStatus(error.message,true); }
  };
  byId("original-json").onclick = () => download("/api/admin/original.json?archive=" + encodeURIComponent(byId("report-source").value), "original-tournament.json");
  async function download(path, filename) {
    try {
      const response = await fetch(path, {headers: {Authorization: "Bearer " + key}});
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || "Не удалось скачать файл.");
      const link = element("a");
      link.href = URL.createObjectURL(await response.blob());
      link.download = filename;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (error) { showStatus(error.message, true); }
  }
  byId("roster-json").onclick = () => download("/api/admin/roster.json", "shark-roster.json");
  byId("backup").onclick = () => download("/api/admin/backup", "tournament-backup.sqlite3");
}
