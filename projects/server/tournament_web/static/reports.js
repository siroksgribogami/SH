function reportCategories() {
  const select = byId("report-category");
  const prior = select.value;
  const state = archived || snapshot;
  byId("original-json").hidden = !state.has_original;
  const names = new Set([...Object.values(state.roster).map(p => p.category), ...Object.keys(state.places || {})]);
  select.replaceChildren(new Option("Все категории", ""), ...[...names].sort().map(n => new Option(n, n)));
  if (names.has(prior)) select.value = prior;
}

function printReport(weighing) {
  const state = archived || snapshot;
  const paper = byId("paper");
  const category = byId("report-category").value;
  const rows = weighing ? Object.values(state.roster) : state.matches.filter(m => m.status === "completed");
  const selected = rows.filter(r => !category || r.category === category);
  if (!selected.length) return showStatus("Для выбранного документа пока нет записей.", true);
  paper.replaceChildren();
  for (const name of [...new Set(selected.map(r => r.category))].sort()) {
    const page = element("section");
    page.append(element("h1", state.name), element("h2", weighing ? "Ведомость взвешивания" : "Протокол результатов схваток"),
      element("h3", name));
    const table = element("table");
    const header = table.createTHead().insertRow();
    const columns = weighing ? ["№", "ФИО", "Клуб", "Возраст", "Вес, кг", "Явка", "Подпись"] :
      ["Ковёр", "Этап", "Красный", "Синий", "Счёт", "Победитель", "Основание"];
    columns.forEach(c => header.append(element("th", c)));
    const body = table.createTBody();
    const group = selected.filter(r => r.category === name);
    if (weighing) group.sort((a,b) => a.name.localeCompare(b.name, "ru"));
    group.forEach((r, i) => {
      const row = body.insertRow();
      const values = weighing ? [i+1, r.name, r.club, r.age, r.weight, r.absent ? "Неявка" : "", ""] :
        [r.mat, r.stage || r.round, r.red, r.blue, r.red_score + " : " + r.blue_score, r[r.winner] || "Ничья", r.reason];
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
    page.append(element("p", weighing ? "Судья на взвешивании __________________" : "Главный секретарь __________________"));
    paper.append(page);
  }
  printPaper();
}

function printPaper() {
  document.body.classList.add("printing-report");
  try { window.print(); } finally { document.body.classList.remove("printing-report"); }
}

function printDiplomas() {
  const state = archived || snapshot;
  const category = byId("report-category").value;
  const pages = [];
  const places = Object.entries(state.places || {}).sort(([a], [b]) => a.localeCompare(b, "ru"));
  for (const [name, entries] of places) {
    if (category && name !== category) continue;
    for (const [place, athlete] of entries) {
      if (place < 1 || place > 3) continue;
      const page = element("section");
      page.className = "diploma";
      page.append(element("p", state.name), element("h1", "Грамота"), element("p", "Награждается"),
        element("h2", athlete), element("p", "За " + place + "-е место"), element("p", name),
        element("p", "Главный судья __________________"));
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
  byId("diplomas").onclick = printDiplomas;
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
