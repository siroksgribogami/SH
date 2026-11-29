const text = (id, value) => { document.getElementById(id).textContent = value; };
async function refreshDisplay() {
  try {
    const response = await fetch("/api/display/mats/" + document.body.dataset.mat, { cache: "no-store" });
    if (!response.ok) throw new Error();
    const { match, live } = await response.json();
    text("competitors", match ? match.red + " — " + match.blue : "Ожидание схватки");
    text("score", live ? live.red_score + " : " + live.blue_score : "");
    text("clock", live ?
      String(Math.floor(live.remaining / 60)).padStart(2, "0") + ":" +
      String(live.remaining % 60).padStart(2, "0") + " · Период " + live.period : "");
    text("status", match && !live ? "Ожидаются данные от пульта." : "");
  } catch {
    text("status", "Связь с сервером потеряна. Показаны последние данные.");
  }
  setTimeout(refreshDisplay, 1000);
}
refreshDisplay();
