/** Hero AQI gauge, weather strip, pollutant cards, sparkline, and personalized suggestion cards. */
import { h, s, byId, fill } from "./dom.js";
import { I18N } from "./i18n.js";

function saveAqiHistory(air) {
  const cityId = air.location.city_id || "geo";
  const key = `saans_history_${cityId}`;
  let hist = [];
  try { hist = JSON.parse(localStorage.getItem(key) || "[]"); } catch { hist = []; }
  const today = new Date().toISOString().slice(0, 10);
  const idx = hist.findIndex((e) => e.date === today);
  const entry = { date: today, aqi: air.current.naqi.value, level: air.current.naqi.level };
  if (idx >= 0) hist[idx] = entry; else hist.push(entry);
  hist = hist.sort((a, b) => a.date.localeCompare(b.date)).slice(-7);
  try { localStorage.setItem(key, JSON.stringify(hist)); } catch { /* ignore */ }
  return hist;
}

function describeSource(air, lang, ago, plural) {
  const src = air.source;
  const when = src.age_minutes != null ? `updated ${ago(src.age_minutes)}` : "";
  if (lang === "hi") {
    if (src.kind === "measured") {
      const near = src.nearest_km != null ? `, निकटतम ${src.nearest_km} किमी दूर` : "";
      return `${src.stations} मॉनिटर रिपोर्ट कर रहे हैं${near}; ${when} • हर 5 मिनट में ऑटो-अपडेट`;
    }
    return `कोई लाइव मॉनिटर उपलब्ध नहीं था। यह CAMS वायुमंडलीय मॉडल का अनुमान है, ${when} • हर 5 मिनट में ऑटो-अपडेट`;
  }
  if (src.kind === "measured") {
    const near = src.nearest_km != null ? `, nearest ${src.nearest_km} km away` : "";
    return `${plural(src.stations, "monitor")} reporting${near}; ${when} • auto-updates every 5 min`;
  }
  return `No live monitor was reachable. These values come from the CAMS model, ${when} • auto-updates every 5 min`;
}

function skySvg(sky) {
  const mk = (paths) => s("svg", {
    width: 16, height: 16, viewBox: "0 0 24 24", fill: "none",
    stroke: "currentColor", "stroke-width": 2.1, "stroke-linecap": "round", "stroke-linejoin": "round",
    "aria-hidden": "true",
  }, paths.map(([tag, attrs]) => s(tag, attrs)));
  if (sky === "sunny") {
    return mk([["circle", { cx: 12, cy: 12, r: 4 }], ["path", { d: "M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" }]]);
  }
  if (sky === "clear_night") return mk([["path", { d: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" }]]);
  if (sky === "rain") return mk([["path", { d: "M4 14.9A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.24" }], ["path", { d: "M16 14v6m-8-6v6m4-4v6" }]]);
  if (sky === "storm") return mk([["path", { d: "M6 16.3A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 .5 8.97" }], ["path", { d: "m13 12-3 5h4l-3 5" }]]);
  if (sky === "fog") return mk([["path", { d: "M4 14.9A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.24" }], ["path", { d: "M5 19h14M7 22h10" }]]);
  if (sky === "partly_cloudy") {
    return mk([["path", { d: "M12 2v2m-7.07.93 1.41 1.41M20 12h2m-2.93-7.07-1.41 1.41" }], ["path", { d: "M15.94 12.1A4 4 0 0 0 9.5 8.6" }], ["path", { d: "M17.5 21H9a4.5 4.5 0 0 1-.89-8.91 5.5 5.5 0 0 1 10.67 1.24A3.5 3.5 0 0 1 17.5 21Z" }]]);
  }
  return mk([["path", { d: "M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z" }]]);
}

/** Create hero and personalized suggestion renderers bound to app runtime helpers. */
export function createHeroRenderer({ state, fmtDate, ago, plural, num, syncLocationUI, getParticleSystem, checkAlert }) {
  function renderPersonalSuggestions(plan) {
    const sec = byId("sec-personal");
    const grid = byId("personal-sugs");
    const titleEl = byId("h-personal");
    if (!sec || !grid) return;
    const items = plan?.personal_suggestions || [];
    if (!state.user && !items.length) {
      sec.hidden = true;
      return;
    }
    const name = state.account?.display_name || state.user?.name || "";
    if (titleEl) {
      titleEl.textContent = name ? `Personalized suggestions for ${name}` : "Personalized suggestions";
    }
    if (!items.length) {
      fill(grid, h("article", { class: "psug-card" },
        h("span", { class: "psug-tag", text: "Profile" }),
        h("h3", { class: "psug-title", text: "Complete your detailed profile for smarter suggestions" }),
        h("p", { class: "psug-detail", text: "Add your age group, health triggers, usual outdoor routine time, and exercise type in the Profile Dashboard." }),
        h("p", { class: "psug-why", text: "Saans compares your schedule against the next 36-hour AQI curve to give tailored recommendations." }),
      ));
    } else {
      fill(grid, items.map((ps) => h("article", { class: "psug-card" },
        h("span", { class: "psug-tag", text: ps.tag || "Personal" }),
        h("h3", { class: "psug-title", text: ps.title }),
        h("p", { class: "psug-detail", text: ps.detail }),
        h("p", { class: "psug-why", text: ps.why }),
      )));
    }
    sec.hidden = false;
    sec.classList.remove("is-visible");
  }

  function renderHero(air, plan) {
    const n = air.current.naqi;
    const c = air.current;
    const wx = air.weather || {};
    const t = I18N[state.lang] || I18N.en;
    const heroEl = byId("hero");
    heroEl.dataset.level = n.level;
    if (wx.sky) heroEl.dataset.sky = wx.sky;
    else delete heroEl.dataset.sky;
    const ps = getParticleSystem();
    if (ps) {
      ps.setLevel(n.level);
      ps.setSky(wx.sky || "");
    }

    const skyPill = byId("sky-pill");
    if (skyPill) {
      const skyKey = wx.sky || "";
      const condLabel = (skyKey && t.skyLabels?.[skyKey]) || wx.condition || "";
      const dateStr = fmtDate(air.fetched_at || air.source?.observed_at);
      const parts = [];
      if (skyKey) parts.push(h("span", { class: "sky-ico" }, skySvg(skyKey)));
      if (condLabel) parts.push(h("strong", { text: condLabel }));
      if (wx.precipitation_mm != null && wx.precipitation_mm > 0) parts.push(h("span", { class: "sky-date", text: `${wx.precipitation_mm} mm` }));
      if (dateStr) {
        if (condLabel) parts.push(h("span", { class: "sky-date", text: "•" }));
        parts.push(h("span", { class: "sky-date", text: dateStr }));
      }
      skyPill.className = `sky-pill${skyKey ? ` is-${skyKey}` : ""}`;
      fill(skyPill, parts);
      skyPill.hidden = parts.length === 0;
    }

    byId("verdict").textContent = plan.headline;
    byId("summary").textContent = plan.summary;
    byId("aqi-cat").textContent = n.category;
    byId("aqi-dom").textContent = `${n.dominant} ${t.mainPollutantSuffix}`;

    const numEl = byId("aqi-num");
    const startVal = Number(numEl.textContent) || 0;
    const endVal = Math.round(n.value);
    const startAt = performance.now();
    const countUp = (now) => {
      const p = Math.min(1, (now - startAt) / 550);
      const eased = 1 - Math.pow(1 - p, 3);
      numEl.textContent = Math.round(startVal + (endVal - startVal) * eased);
      if (p < 1) requestAnimationFrame(countUp);
      else numEl.textContent = endVal;
    };
    requestAnimationFrame(countUp);
    byId("arc").setAttribute("stroke-dasharray", `${Math.min(100, n.value / 5)} 100`);

    const bBadge = byId("breathing-badge");
    if (bBadge && plan.breathing_score != null) {
      bBadge.textContent = `${t.breathingScore}: ${plan.breathing_score}/100`;
      bBadge.hidden = false;
    }

    const wxStrip = byId("weather-strip");
    if (wxStrip) {
      const wxSvg = (dPaths) => s("svg", {
        width: 16, height: 16, viewBox: "0 0 24 24", fill: "none",
        stroke: "currentColor", "stroke-width": 2.2, "stroke-linecap": "round", "stroke-linejoin": "round",
        "aria-hidden": "true",
      }, dPaths.map((d) => s("path", { d })));
      const makeWxCard = (cls, dPaths, val, lbl) => h("div", { class: `weather-card ${cls}` },
        h("span", { class: "wx-ico" }, wxSvg(dPaths)),
        h("strong", { class: "wx-val", text: val }),
        h("span", { class: "wx-lbl", text: lbl }));
      const cards = [];
      if (wx.temp_c != null) cards.push(makeWxCard("wx-temp", ["M14 14.76V3.5a2.5 2.5 0 0 0-5 0v11.26a4.5 4.5 0 1 0 5 0Z"], `${Math.round(wx.temp_c)}°C`, t.wxTemp || "Temp"));
      if (wx.humidity != null) cards.push(makeWxCard("wx-hum", ["M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"], `${Math.round(wx.humidity)}%`, t.wxHumidity || "Humidity"));
      if (wx.wind_kmh != null) {
        cards.push(makeWxCard("wx-wind", ["M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2", "M9.6 4.6A2 2 0 1 1 11 8H2", "M12.6 19.4A2 2 0 1 0 14 16H2"], `${Math.round(wx.wind_kmh)} km/h`, t.wxWind || "Wind"));
      }
      fill(wxStrip, cards);
      wxStrip.hidden = cards.length === 0;
    }

    const measured = air.source.kind === "measured";
    fill(byId("freshness"),
      h("span", { class: `badge ${measured ? "measured" : "model"}`, text: measured ? t.liveMonitors : t.modelEstimate }),
      h("span", { text: describeSource(air, state.lang, ago, plural) }));

    const pm = (k) => air.components[k] === "measured" ? "measured" : "model";
    const items = [
      ["PM2.5", c.pm25, pm("pm25")],
      ["PM10", c.pm10, pm("pm10")],
      ["NO₂", c.no2, "model"],
      ["O₃", c.o3, "model"],
      ["SO₂", c.so2, "model"],
      ["CO", c.co, "model"],
    ].filter(([, v]) => v != null);
    fill(byId("pollutants"), items.map(([k, v, src]) => h("li", { class: `pollutant-card${n.dominant === k ? " is-dominant" : ""}` },
      h("div", { class: "p-top" }, h("span", { class: "k", text: k }), h("span", { class: `p-src ${src}`, text: src })),
      h("strong", { class: "v", text: num(v) }),
      h("span", { class: "u", text: "µg/m³" }))));

    fill(byId("facts"),
      h("div", {}, h("dt", { text: `≈${plan.cigarettes}` }), h("dd", { text: `${plan.cigarettes} ${t.cigsSuffix}` })),
      plan.pm25_vs_who && h("div", {}, h("dt", { text: `${plan.pm25_vs_who}×` }), h("dd", { text: t.whoSuffix })));

    syncLocationUI(air.location.name);

    const bandEl = byId("aqi-band-progress");
    if (bandEl) {
      const bands = [0, 51, 101, 201, 301, 401, 501];
      const bandNames = ["Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"];
      const aqi = n.value;
      const upperIdx = bands.findIndex((b) => b > aqi);
      if (upperIdx > 0) {
        const lower = bands[upperIdx - 1];
        const upper = bands[upperIdx];
        const pct = Math.max(0, Math.min(100, Math.round(((aqi - lower) / (upper - lower)) * 100)));
        const ptsFrom = Math.max(0, upper - aqi);
        const nextBand = bandNames[upperIdx];
        const prog = h("progress", { max: 100, value: pct });
        const labelText = nextBand ? `${ptsFrom} ${t.ptsTo} ${nextBand}` : t.severeCeiling;
        bandEl.className = `aqi-band-progress lv-${n.level}`;
        fill(bandEl, h("span", { class: "band-label", text: labelText }), prog, h("span", { class: "band-pts", text: `${pct}%` }));
        bandEl.hidden = false;
      } else {
        bandEl.hidden = true;
      }
    }

    const hist = saveAqiHistory(air);
    const sparkWrap = byId("sparkline-wrap");
    if (sparkWrap && hist.length >= 2) {
      const W = 80;
      const H = 28;
      const vals = hist.map((e) => e.aqi);
      const minV = Math.min(...vals);
      const maxV = Math.max(...vals);
      const range = maxV - minV || 1;
      const pts = hist.map((e, i) => ({
        x: (i / (hist.length - 1)) * W,
        y: H - ((e.aqi - minV) / range) * (H - 4) - 2,
        aqi: e.aqi,
      }));
      const pathD = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
      const lastPt = pts[pts.length - 1];
      const svgNS = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(svgNS, "svg");
      svg.setAttribute("width", String(W));
      svg.setAttribute("height", String(H));
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
      svg.setAttribute("class", "sparkline-svg");
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", `7-day AQI history from ${vals[0]} to ${vals[vals.length - 1]}`);
      const pathEl = document.createElementNS(svgNS, "path");
      pathEl.setAttribute("d", pathD);
      pathEl.setAttribute("fill", "none");
      pathEl.setAttribute("stroke", "var(--c, #F2C500)");
      pathEl.setAttribute("stroke-width", "2");
      pathEl.setAttribute("stroke-linecap", "round");
      pathEl.setAttribute("stroke-linejoin", "round");
      pathEl.setAttribute("opacity", "0.9");
      svg.appendChild(pathEl);
      pts.forEach((p) => {
        const dot = document.createElementNS(svgNS, "circle");
        dot.setAttribute("cx", p.x.toFixed(1));
        dot.setAttribute("cy", p.y.toFixed(1));
        dot.setAttribute("r", p === lastPt ? "3.5" : "2.5");
        dot.setAttribute("fill", p === lastPt ? "var(--c, #F2C500)" : "var(--surface, #fff)");
        dot.setAttribute("stroke", "var(--c, #F2C500)");
        dot.setAttribute("stroke-width", "1.5");
        svg.appendChild(dot);
      });
      fill(sparkWrap, h("span", { text: t.trend7d }), svg);
      sparkWrap.hidden = false;
    } else if (sparkWrap) {
      sparkWrap.hidden = true;
    }

    checkAlert(air, plan);
  }

  return { renderHero, renderPersonalSuggestions };
}
