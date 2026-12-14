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
function fitNames() {
  const names = [...document.querySelectorAll(".corner h2")];
  for (const name of names) name.style.fontSize = "";
  let size = parseFloat(getComputedStyle(names[0]).fontSize);
  while (size > 11 && names.some(name => name.scrollWidth > name.clientWidth + 1 ||
                                         name.scrollHeight > name.clientHeight + 1)) {
    size -= 1;
    for (const name of names) name.style.fontSize = size + "px";
  }
}
window.addEventListener("resize", fitNames);
async function refreshDisplay() {
  try {
    const response = await fetch("/api/display/mats/" + document.body.dataset.mat, { cache: "no-store" });
    if (!response.ok) throw new Error();
    const { match, live, stale } = await response.json();
    for (const corner of document.querySelectorAll(".corner")) corner.classList.toggle("waiting", !match);
    text("category", match?.category ?? "Табло турнира");
    text("bout", match?.position ?? "—");
    text("details", match ? [match.stage || match.round, live ? "Период " + live.period : ""].filter(Boolean).join(" / ") : "");
    for (const side of ["red", "blue"]) {
      text(side + "-name", match?.[side] ?? "");
      text(side + "-score", live?.[side + "_score"] ?? "—");
      passivity(side, live?.[side + "_passivity"] ?? 0);
    }
    fitNames();
    const remaining = live?.remaining;
    text("clock", remaining == null ? "—" :
      String(Math.floor(remaining / 60)).padStart(2, "0") + ":" + String(remaining % 60).padStart(2, "0"));
    text("status", !match ? "Ожидание схватки" : !live ? "Ожидаются данные от пульта." :
      stale ? "Нет связи с пультом. Последний счёт, время остановлено на экране." :
      live.running ? "Идёт время" : remaining ? "На паузе" : "Время истекло");
  } catch {
    text("status", "Связь с сервером потеряна. Показаны последние данные.");
  }
  setTimeout(refreshDisplay, 1000);
}
refreshDisplay();
