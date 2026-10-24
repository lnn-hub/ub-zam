"""Түгжрэлийн өгөгдлийг браузерт харах HTML хуудас үүсгэнэ (компаниудад үзүүлэх, шалгахад).

    UBZAM_PROBES_DB=data/demo.sqlite3 .venv/bin/python -m tools.traffic_preview preview/index.html
    cd preview && python3 -m http.server 8765      # дараа нь http://localhost:8765

Хуудсыг file://-ээр шууд нээвэл газрын зургийн tile хаагддаг тул заавал http-ээр нээнэ.
"""
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from app import config, main, traffic

UB_BBOX = (47.80, 106.65, 48.00, 107.15)
DAYS = {"weekday": ("Ажлын өдөр", datetime(2026, 10, 26)), "saturday": ("Бямба", datetime(2026, 10, 31)),
        "sunday": ("Ням", datetime(2026, 11, 1))}
FIRST_MIN, LAST_MIN, STEP_MIN = 5 * 60, 23 * 60 + 30, 30


def build_data() -> dict:
    tz = main.RULES.tz
    segments: dict[int, dict] = {}
    frames: dict[str, list[dict[int, float]]] = {}
    for key, (_, day) in DAYS.items():
        frames[key] = []
        for minute in range(FIRST_MIN, LAST_MIN + 1, STEP_MIN):
            when = (day + timedelta(minutes=minute)).replace(tzinfo=tz)
            speeds = {}
            for s in traffic.traffic_map(main.STORE, when, UB_BBOX):
                segments.setdefault(s["edge_id"], {
                    "shape": [[round(a, 5), round(b, 5)] for a, b in s["shape"]],
                    "name": s["name"],
                    "free": s["free_flow_kmh"],
                })
                speeds[s["edge_id"]] = s["speed_kmh"]
            frames[key].append(speeds)
    ids = sorted(segments)
    return {
        "segments": [segments[i] for i in ids],
        "frames": {k: [[round(f.get(i, 0), 1) for i in ids] for f in fs] for k, fs in frames.items()},
        "days": {k: label for k, (label, _) in DAYS.items()},
        "first": FIRST_MIN,
        "step": STEP_MIN,
        "demo": "demo" in str(config.PROBES_DB),
    }


def main_cli() -> None:
    if len(sys.argv) != 2:
        sys.exit("Хэрэглээ: python -m tools.traffic_preview <гаралтын.html>")
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    data = build_data()
    html = TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    out.write_text(html, encoding="utf-8")
    print(f"{out}: {len(data['segments'])} замын хэсэг, {out.stat().st_size // 1024} KB")


TEMPLATE = r"""<!doctype html>
<html lang="mn">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Улаанбаатарын түгжрэл</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
  :root { --bg:#fff; --fg:#1d2327; --muted:#5f6b72; --line:#e6e9eb; --brand:#0f7b4a;
          --free:#2e9d4f; --slow:#f29b0f; --jam:#e0392b; --stopped:#7b1f1f; }
  @media (prefers-color-scheme: dark) { :root { --bg:#1b1f22; --fg:#eef1f2; --muted:#a3aeb4; --line:#30373b; } }
  * { box-sizing: border-box; }
  html, body, #map { height: 100%; margin: 0; }
  body { font-family: -apple-system, "Segoe UI", Roboto, sans-serif; color: var(--fg); background: var(--bg); }
  .panel { position: absolute; z-index: 1000; top: 16px; left: 16px; width: 360px; max-height: calc(100% - 32px);
           overflow: auto; background: var(--bg); border-radius: 18px; box-shadow: 0 6px 24px #0004; padding: 18px; }
  h1 { font-size: 20px; margin: 0; } .sub { color: var(--muted); font-size: 13px; margin: 2px 0 14px; }
  .days { display: flex; background: var(--line); border-radius: 12px; padding: 3px; gap: 3px; }
  .days button { flex: 1; border: 0; background: transparent; color: var(--fg); padding: 8px 4px; border-radius: 9px;
                 font-size: 14px; cursor: pointer; }
  .days button.on { background: var(--bg); font-weight: 600; box-shadow: 0 1px 3px #0003; }
  .time { display: flex; align-items: center; gap: 12px; margin: 14px 0 4px; }
  .clock { font-size: 40px; font-weight: 700; font-variant-numeric: tabular-nums; letter-spacing: -1px; }
  .play { width: 44px; height: 44px; border-radius: 50%; border: 0; background: var(--brand); color: #fff;
          font-size: 18px; cursor: pointer; }
  .period { color: var(--muted); font-size: 14px; }
  input[type=range] { width: 100%; accent-color: var(--brand); }
  .ticks { display: flex; justify-content: space-between; color: var(--muted); font-size: 11px; }
  .summary { margin: 16px 0 6px; font-size: 15px; font-weight: 600; }
  .bar { display: flex; height: 10px; border-radius: 5px; overflow: hidden; background: var(--line); }
  .bar div { transition: width .3s; }
  h2 { font-size: 13px; text-transform: uppercase; letter-spacing: .5px; color: var(--muted); margin: 18px 0 8px; }
  .legend div { display: flex; align-items: center; gap: 10px; margin: 6px 0; font-size: 14px; }
  .legend i { width: 26px; height: 7px; border-radius: 4px; flex: none; }
  .legend small { color: var(--muted); display: block; font-size: 12px; }
  .top div { display: flex; align-items: center; gap: 10px; padding: 8px; margin: 0 -8px; border-radius: 10px; cursor: pointer; }
  .top div:hover { background: var(--line); }
  .top b { flex: 1; font-weight: 500; font-size: 14px; } .top span { color: var(--muted); font-size: 13px; white-space: nowrap; }
  .dot { width: 10px; height: 10px; border-radius: 50%; flex: none; }
  .note { margin-top: 14px; font-size: 12px; color: var(--muted); }
  .demo { background: #fff4d6; color: #6b4e00; padding: 8px 10px; border-radius: 10px; font-size: 12px; margin-top: 12px; }
  .leaflet-popup-content { font-size: 14px; line-height: 1.45; margin: 12px 16px; }
  .leaflet-popup-content b { font-size: 15px; }
  @media (max-width: 600px) {
    .panel { top: auto; bottom: 0; left: 0; width: 100%; max-height: 55%; border-radius: 18px 18px 0 0; padding: 14px 16px; }
    .clock { font-size: 32px; } .legend, .legend + h2, .top { display: none; }
  }
</style>
</head>
<body>
<div id="map"></div>
<div class="panel">
  <h1>🚦 Улаанбаатарын түгжрэл</h1>
  <div class="sub">Замын өнгө тухайн цагийн хурдыг харуулна. Зам дээр дарж дэлгэрэнгүйг харна уу.</div>
  <div class="days" id="days"></div>
  <div class="time">
    <button class="play" id="play" title="Өдрийн туршид тоглуулах">▶</button>
    <div><div class="clock" id="clock">08:30</div><div class="period" id="period"></div></div>
  </div>
  <input type="range" id="slider" min="0" step="1">
  <div class="ticks"><span>05:00</span><span>09:00</span><span>13:00</span><span>18:00</span><span>23:30</span></div>
  <div class="summary" id="summary"></div>
  <div class="bar" id="bar"></div>
  <h2>Өнгө юу гэсэн үг вэ</h2>
  <div class="legend">
    <div><i style="background:var(--free)"></i><span>Чөлөөтэй<small>Хэвийн хурдаараа явж байна</small></span></div>
    <div><i style="background:var(--slow)"></i><span>Удаан<small>Хэвийн хурдны 50–75%</small></span></div>
    <div><i style="background:var(--jam)"></i><span>Түгжрэлтэй<small>Хэвийн хурдны тал хүрэхгүй</small></span></div>
    <div><i style="background:var(--stopped)"></i><span>Бараг зогссон<small>Хэвийн хурдны 25% хүрэхгүй</small></span></div>
  </div>
  <h2>Хамгийн түгжрэлтэй гудамжууд</h2>
  <div class="top" id="top"></div>
  <div class="demo" id="demo" hidden>⚠ Туршилтын (зохиомол) өгөгдөл. Жинхэнэ өгөгдөл цугларахад яг ингэж харагдана.</div>
  <div class="note">УБ Зам · Газрын зураг © OpenStreetMap contributors © CARTO</div>
</div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const D = __DATA__;
const COLORS = { free: "#2e9d4f", slow: "#f29b0f", jam: "#e0392b", stopped: "#7b1f1f" };
const LABELS = { free: "Чөлөөтэй", slow: "Удаан", jam: "Түгжрэлтэй", stopped: "Бараг зогссон" };
const level = r => r >= .75 ? "free" : r >= .5 ? "slow" : r >= .25 ? "jam" : "stopped";
const fmt = m => String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
const period = m => m < 7*60 ? "Өглөө эрт" : m < 10*60 ? "Өглөөний оргил цаг" : m < 17*60 ? "Өдөр"
                  : m < 19*60+30 ? "Оройн оргил цаг" : "Орой";

const dark = matchMedia("(prefers-color-scheme: dark)").matches;
const map = L.map("map", { preferCanvas: true, zoomControl: false }).setView([47.913, 106.905], 13);
L.control.zoom({ position: "topright" }).addTo(map);
L.tileLayer(`https://{s}.basemaps.cartocdn.com/${dark ? "dark_all" : "light_all"}/{z}/{x}/{y}{r}.png`,
  { subdomains: "abcd", maxZoom: 19, attribution: "© OpenStreetMap contributors © CARTO" }).addTo(map);

const lengths = D.segments.map(s => s.shape.reduce((sum, p, i) =>
  i ? sum + map.distance(s.shape[i - 1], p) : 0, 0));
const casing = [], lines = [];
D.segments.forEach((s, i) => {
  casing.push(L.polyline(s.shape, { color: dark ? "#000" : "#fff", weight: 9, opacity: .9, interactive: false }).addTo(map));
  lines.push(L.polyline(s.shape, { weight: 5, opacity: .95 }).addTo(map).on("click", e => popup(i, e.latlng)));
});
map.on("zoomend", () => { const w = Math.max(3, map.getZoom() - 8);
  lines.forEach(l => l.setStyle({ weight: w })); casing.forEach(l => l.setStyle({ weight: w + 4 })); });

let day = "weekday", idx = (8 * 60 + 30 - D.first) / D.step;
const slider = document.getElementById("slider");
slider.max = D.frames.weekday.length - 1; slider.value = idx;
const daysEl = document.getElementById("days");
for (const [k, label] of Object.entries(D.days)) {
  const b = document.createElement("button"); b.textContent = label; b.dataset.k = k;
  b.onclick = () => { day = k; draw(); }; daysEl.appendChild(b);
}
document.getElementById("demo").hidden = !D.demo;

function popup(i, latlng) {
  const s = D.segments[i], v = D.frames[day][idx][i];
  if (!v) return;
  const r = Math.min(v / s.free, 1), lv = level(r);
  const slower = r < .67 ? `<br>Хэвийн үеэсээ <b>${(1 / r).toFixed(1)} дахин</b> удаан` : "";
  L.popup().setLatLng(latlng).setContent(
    `<b>${s.name || "Нэргүй зам"}</b><br><span style="color:${COLORS[lv]}">● ${LABELS[lv]}</span><br>` +
    `Одоогийн хурд: <b>${Math.round(v)} км/ц</b><br>Хэвийн хурд: ${Math.round(s.free)} км/ц${slower}`).openOn(map);
}

function draw() {
  idx = +slider.value;
  const minute = D.first + idx * D.step, speeds = D.frames[day][idx];
  document.getElementById("clock").textContent = fmt(minute);
  document.getElementById("period").textContent = D.days[day] + " · " + period(minute);
  [...daysEl.children].forEach(b => b.classList.toggle("on", b.dataset.k === day));

  const total = { free: 0, slow: 0, jam: 0, stopped: 0 }, streets = {};
  lines.forEach((line, i) => {
    const v = speeds[i], s = D.segments[i];
    if (!v) { line.setStyle({ opacity: 0 }); casing[i].setStyle({ opacity: 0 }); return; }
    const lv = level(Math.min(v / s.free, 1));
    line.setStyle({ color: COLORS[lv], opacity: .95 }); casing[i].setStyle({ opacity: .9 });
    total[lv] += lengths[i];
    if (s.name) {
      const st = streets[s.name] ||= { len: 0, time: 0, freeTime: 0, ids: [] };
      st.len += lengths[i]; st.time += lengths[i] / v; st.freeTime += lengths[i] / s.free; st.ids.push(i);
    }
  });

  const sum = Object.values(total).reduce((a, b) => a + b, 0) || 1;
  document.getElementById("bar").innerHTML = ["free", "slow", "jam", "stopped"].map(k =>
    `<div style="width:${100 * total[k] / sum}%;background:${COLORS[k]}" title="${LABELS[k]}"></div>`).join("");
  const jammed = Math.round(100 * (total.jam + total.stopped) / sum);
  document.getElementById("summary").textContent = jammed >= 15
    ? `Замуудын ${jammed}% нь түгжрэлтэй байна` : "Ихэнх зам чөлөөтэй байна 👍";

  const top = Object.entries(streets).filter(([, s]) => s.len > 400)
    .map(([name, s]) => ({ name, ...s, kmh: s.len / s.time, ratio: s.freeTime / s.time }))
    .sort((a, b) => a.ratio - b.ratio).slice(0, 5);
  const topEl = document.getElementById("top");
  topEl.innerHTML = top.length && top[0].ratio < .75 ? "" : "<span style='color:var(--muted);font-size:14px'>Түгжрэлтэй гудамж алга</span>";
  top.filter(t => t.ratio < .75).forEach(t => {
    const row = document.createElement("div");
    row.innerHTML = `<span class="dot" style="background:${COLORS[level(t.ratio)]}"></span><b>${t.name}</b>` +
      `<span>${Math.round(t.kmh)} км/ц</span>`;
    row.onclick = () => map.fitBounds(L.featureGroup(t.ids.map(i => lines[i])).getBounds(), { padding: [60, 60] });
    topEl.appendChild(row);
  });
}

let timer = null;
const playBtn = document.getElementById("play");
playBtn.onclick = () => {
  if (timer) { clearInterval(timer); timer = null; playBtn.textContent = "▶"; return; }
  playBtn.textContent = "⏸";
  timer = setInterval(() => { slider.value = (+slider.value + 1) % (+slider.max + 1); draw(); }, 600);
};
slider.oninput = draw;
draw();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main_cli()
