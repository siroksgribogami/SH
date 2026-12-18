const text = (id, value) => { document.getElementById(id).textContent = value; };
function passivity(side, count) {
  const markers = document.getElementById(side + "-passivity");
  markers.setAttribute("aria-label", String(count) + " из 3");
  markers.replaceChildren(...[0, 1, 2].map(index => {
    const marker = document.createElement("i");
    marker.classList.toggle("marked", index < count);
    marker.setAttribute("aria-hidden", "true");
    return marker;
  }));
}
let options = {};
function fitBoard() {
  for (const [key, selector] of Object.entries({
    score:".corner strong", names:".corner h2", marks:".board-passivity",
    category:"#category,#details", numbers:".board-meta", clock:".board-timer"
  })) {
    for (const node of document.querySelectorAll(selector)) {
      node.hidden = options[key] === false;
    }
  }
  for (const [key,selector] of [["score_size",".corner strong"],["clock_size","#clock"]]) {
    const nodes = [...document.querySelectorAll(selector)];
    for (const node of nodes) node.style.fontSize = "";
    let size = parseFloat(getComputedStyle(nodes[0]).fontSize)*(options[key] || 100)/100;
    do {
      for (const node of nodes) node.style.fontSize = size+"px";
      size -= 2;
    } while (size > 8 && nodes.some(n => n.scrollWidth > n.clientWidth+1));
  }
  const names = [...document.querySelectorAll(".corner h2")];
  for (const name of names) name.style.fontSize = "";
  let size = parseFloat(getComputedStyle(names[0]).fontSize)*(options.names_size || 100)/100;
  for (const name of names) name.style.fontSize = size + "px";
  while (size > 11 && names.some(name => name.scrollWidth > name.clientWidth + 1 ||
                                         name.scrollHeight > name.clientHeight + 1)) {
    size -= 1;
    for (const name of names) name.style.fontSize = size + "px";
  }
}
window.addEventListener("resize", fitBoard);
async function refreshDisplay() {
  try {
    const response = await fetch("/api/display/mats/" + document.body.dataset.mat, { cache: "no-store" });
    if (!response.ok) throw new Error();
    const { match, live, stale } = await response.json();
    options = {...live?.board};
    if (match?.scoreless) Object.assign(options, {score: false, marks: false});
    for (const corner of document.querySelectorAll(".corner")) corner.classList.toggle("waiting", !match);
    text("category", match?.category ?? "Табло турнира");
    text("bout", match?.position ?? "—");
    text("details", match ? [match.stage || match.round, live && !match.scoreless ? "Период " + live.period : ""].filter(Boolean).join(" / ") : "");
    for (const side of ["red", "blue"]) {
      text(side + "-name", (match?.[side] ?? "").trim().split(/\s+/).slice(0, 2).join(" "));
      text(side + "-score", live && options.score !== false ? String(live[side + "_score"]).padStart(options.digits || 1,"0") : "—");
      passivity(side, live?.[side + "_passivity"] ?? 0);
    }
    const remaining = live?.remaining;
    text("clock", remaining == null ? "—" :
      String(Math.floor(remaining / 60)).padStart(options.leading_zero === false ? 1 : 2, "0") + ":" + String(remaining % 60).padStart(2, "0"));
    fitBoard();
    text("status", !match ? "Ожидание схватки" : !live ? "Ожидаются данные от пульта." :
      stale ? "Нет связи с пультом. Показаны последние данные." :
      live.running ? "Идёт время" : remaining ? "На паузе" : "Время истекло");
  } catch {
    text("status", "Связь с сервером потеряна. Показаны последние данные.");
  }
  setTimeout(refreshDisplay, 1000);
}
refreshDisplay();
