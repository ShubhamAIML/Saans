import { h, s, fill } from "./dom.js";

const IST = "Asia/Kolkata";
export const LEVELS = ["Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"];

export const hourLabel = (iso) =>
  new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", timeZone: IST }).replace(" ", " ").toLowerCase();
const dayLabel = (iso) => new Date(iso).toLocaleDateString("en-IN", { weekday: "short", timeZone: IST });

function niceMax(v) {
  const steps = [60, 100, 150, 200, 300, 400, 600, 800, 1000];
  return steps.find((x) => x >= v * 1.05) || Math.ceil(v / 100) * 100;
}

export function renderLegend(ul) {
  fill(ul, LEVELS.map((name, i) => h("li", { class: `lv-${i}` }, h("i"), name)));
}

/** 36 hourly bars of PM2.5, coloured by the NAQI band of that hour. */
export function renderForecast(host, hourly, best, setReadout) {
  const rows = hourly.filter((r) => !r.past && r.pm25 != null).slice(0, 36);
  if (rows.length < 4) {
    fill(host, h("p", { class: "fine", text: "The hourly forecast is not available right now." }));
    return;
  }
  const W = 720, H = 240, L = 36, R = 6, T = 16, B = 38;
  const max = niceMax(Math.max(...rows.map((r) => r.pm25)));
  const bw = (W - L - R) / rows.length;
  const y = (v) => T + (H - T - B) * (1 - v / max);
  const svg = s("svg", {
    viewBox: `0 0 ${W} ${H}`, class: "forecast", role: "img",
    "aria-label": `Hourly PM2.5 forecast for the next ${rows.length} hours, from ${Math.round(Math.min(...rows.map((r) => r.pm25)))} to ${Math.round(Math.max(...rows.map((r) => r.pm25)))} micrograms per cubic metre.`,
  });

  for (const v of [0, max / 2, max]) {
    svg.append(s("line", { class: "grid", x1: L, x2: W - R, y1: y(v), y2: y(v) }));
    svg.append(s("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end", text: Math.round(v) }));
  }
  for (const [v, label] of [[60, "India 60"], [15, "WHO 15"]]) {
    if (v < max) {
      svg.append(s("line", { class: "ref", x1: L, x2: W - R, y1: y(v), y2: y(v) }));
      svg.append(s("text", { x: W - R - 2, y: y(v) - 4, "text-anchor": "end", text: label }));
    }
  }

  const startIdx = best ? rows.findIndex((r) => r.t === best.start) : -1;
  if (startIdx >= 0) {
    const n = Math.min(best.hours, rows.length - startIdx);
    svg.append(s("rect", { class: "win", x: L + startIdx * bw, y: T, width: n * bw, height: H - T - B }));
    svg.append(s("line", { class: "win-edge", x1: L + startIdx * bw, x2: L + (startIdx + n) * bw, y1: H - B + 3, y2: H - B + 3 }));
  }

  rows.forEach((r, i) => {
    const x = L + i * bw, top = y(r.pm25);
    const rect = s("rect", {
      class: `bar lv-${r.level ?? 2}`, x: x + 1, y: top, width: Math.max(bw - 2, 1),
      height: Math.max(H - B - top, 1), rx: 2,
    });
    const text = `${dayLabel(r.t)} ${hourLabel(r.t)}: PM2.5 ${Math.round(r.pm25)} µg/m³, AQI ${r.aqi} (${LEVELS[r.level] ?? "n/a"})`;
    rect.append(s("title", { text }));
    const show = () => setReadout(text, rect);
    rect.addEventListener("pointerenter", show);
    rect.addEventListener("click", show);
    svg.append(rect);
    if ((r.hour % 3 === 0 && i >= 2) || i === 0) {
      svg.append(s("text", { x: x + bw / 2, y: H - B + 17, "text-anchor": "middle", class: i === 0 ? "now-t" : "", text: i === 0 ? "now" : hourLabel(r.t) }));
      if (r.hour === 0) svg.append(s("text", { x: x + bw / 2, y: H - B + 31, "text-anchor": "middle", text: dayLabel(r.t) }));
    }
  });
  fill(host, svg);
}

export function renderTable(host, hourly) {
  const rows = hourly.filter((r) => !r.past && r.pm25 != null).slice(0, 36);
  fill(host, h("table", {},
    h("thead", {}, h("tr", {}, ["Time", "PM2.5 (µg/m³)", "AQI", "Band"].map((t) => h("th", { scope: "col", text: t })))),
    h("tbody", {}, rows.map((r) => h("tr", {},
      h("td", { text: `${dayLabel(r.t)} ${hourLabel(r.t)}` }),
      h("td", { text: Math.round(r.pm25) }), h("td", { text: r.aqi ?? "–" }),
      h("td", { text: LEVELS[r.level] ?? "–" }))))));
}
