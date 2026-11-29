import { h, s, $, $$, byId, fill } from "./dom.js";
import { renderForecast, renderTable, renderLegend, LEVELS } from "./chart.js";
import { PERSONAS, I18N, PROVIDERS, LANG_NAMES } from "./i18n.js";
import { bindCityCombobox } from "./search.js";
import { initShareHandlers } from "./share.js";
import { createParticleSystem } from "./particles.js";
import { createProfileManager } from "./profile_ui.js";
import { createAlertController } from "./alerts.js";
import { createChatController } from "./chat.js";
import { createBoardController } from "./board.js";
import { createLocationDetector } from "./location.js";

const IST = "Asia/Kolkata";
const AUTO_REFRESH_MS = 5 * 60 * 1000;
const state = {
  cfg: null, loc: null, geoCoords: null, userPickedLoc: false, lang: "en",
  personal: false, air: null, plan: null, ai: null, seq: 0, lastAirAt: 0, lastAutoTryAt: 0,
  user: null, account: null, savedProfiles: [], activeProfileId: null, activeEnv: null, sheetsEnabled: false, autoMatchedLocKey: "",
  dashEditId: null, dashLoc: null, timerEditId: null
};
let particleSystem = null;
let currentSelectedLabel = "";

function syncLocationUI(displayName) {
  currentSelectedLabel = displayName || "";
  const inp = byId("city-search");
  if (inp && displayName && document.activeElement !== inp) {
    inp.value = displayName;
  }
  const wrap = byId("selected-city");
  const nameEl = byId("selected-city-name");
  const stateEl = byId("selected-city-state");
  if (wrap && nameEl && stateEl) {
    if (displayName) {
      const parts = displayName.split(",").map((s) => s.trim()).filter(Boolean);
      nameEl.textContent = parts[0] || displayName;
      stateEl.textContent = parts.length > 1 ? `, ${parts.slice(1).join(", ")}` : "";
      wrap.hidden = false;
    } else {
      wrap.hidden = true;
    }
  }
}

/* ------------------------------------------------------------------ api */
class ApiError extends Error {
  constructor(message, status, body) { super(message); this.status = status; this.body = body; }
}
async function api(path, opts = {}) {
  let res;
  try { res = await fetch(path, { cache: "no-store", ...opts }); }
  catch { throw new ApiError("You seem to be offline. Check your connection and try again.", 0); }
  let body = null;
  try { body = await res.json(); } catch { /* non-JSON error page */ }
  if (!res.ok) throw new ApiError(body?.message || `Request failed (${res.status}).`, res.status, body);
  return body;
}
const post = (path, data) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
const del = (path) => api(path, { method: "DELETE" });

/* ------------------------------------------------------------------ formatting */
const fmtTime = (iso) => !iso ? "" : new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: IST }).replace(",", "") + " IST";
const fmtDate = (iso) => {
  const d = iso ? new Date(iso) : new Date();
  return d.toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: IST });
};
const ago = (m) => m == null ? "" : m < 2 ? "just now" : m < 90 ? `${m} min ago` : `${Math.round(m / 60)} h ago`;
const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const num = (v) => v == null ? "–" : Math.round(v);

/* ------------------------------------------------------------------ form <-> profile */
function readProfile() {
  const n = (id, d) => { const el = byId(id); if (!el) return d; const v = el.value.trim(); return v === "" ? d : Number(v); };
  return {
    members: $$('input[name="members"]:checked').map((i) => i.value),
    commute: { mode: byId("commute-mode")?.value || "car", km: n("commute-km", 0), days: n("commute-days", 0) },
    home: { room_sqft: n("home-sqft", 160), ceiling_ft: n("home-ceil", 9), purifier_cadr_cfm: n("home-cadr", 0) },
    environment: state.activeEnv || {},
    lang: state.lang,
  };
}
function writeProfile(p) {
  const setVal = (id, v) => { const el = byId(id); if (el) el.value = v; };
  $$('input[name="members"]').forEach((i) => { i.checked = p.members.includes(i.value); });
  setVal("commute-mode", p.mode); setVal("commute-km", p.km); setVal("commute-days", p.days);
  setVal("home-sqft", p.sqft); setVal("home-ceil", p.ceil); setVal("home-cadr", p.cadr);
  syncCommute();
}
function writeProfileFromServer(p) {
  if (!p) return;
  state.activeEnv = p.environment || null;
  writeProfile({
    members: p.members || [],
    mode: p.commute?.mode || "car",
    km: p.commute?.km ?? 10,
    days: p.commute?.days ?? 5,
    sqft: p.home?.room_sqft ?? 160,
    ceil: p.home?.ceiling_ft ?? 9,
    cadr: p.home?.purifier_cadr_cfm ?? 0,
  });
}
function haversineKm(la1, lo1, la2, lo2) {
  const R = 6371.0088;
  const r1 = (la1 * Math.PI) / 180, r2 = (la2 * Math.PI) / 180;
  const dp = ((la2 - la1) * Math.PI) / 180, dl = ((lo2 - lo1) * Math.PI) / 180;
  const a = Math.sin(dp / 2) ** 2 + Math.cos(r1) * Math.cos(r2) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}
function findMatchingProfile(loc, air) {
  if (!state.savedProfiles.length || !loc) return null;
  const cid = air?.location?.city_id || loc.city || null;
  if (cid) {
    const byCid = state.savedProfiles.find((sp) => sp.location?.city_id === cid);
    if (byCid) return byCid;
  }
  const nameBase = (air?.location?.name || loc.name || "").split(",")[0].trim().toLowerCase();
  if (nameBase) {
    const byName = state.savedProfiles.find((sp) => (sp.location?.name || "").split(",")[0].trim().toLowerCase() === nameBase);
    if (byName) return byName;
  }
  if (loc.lat != null && loc.lon != null) {
    return state.savedProfiles.find((sp) => sp.location?.lat != null && haversineKm(loc.lat, loc.lon, sp.location.lat, sp.location.lon) <= 20) || null;
  }
  return null;
}
function syncCommute(modeId = "commute-mode", kmId = "commute-km", daysId = "commute-days") {
  const modeEl = byId(modeId);
  const kmEl = byId(kmId);
  const daysEl = byId(daysId);
  if (!modeEl || !kmEl || !daysEl) return;
  const wfh = modeEl.value === "wfh";
  kmEl.disabled = wfh;
  daysEl.disabled = wfh;
}
function validateForm(formId = "profile-form") {
  for (const input of $$(`#${formId} input[type=number]`)) {
    if (input.disabled || input.checkValidity()) continue;
    const label = input.closest("label").querySelector("span").textContent.replace(/\(.*\)/, "").trim();
    return `${label} must be between ${input.min} and ${input.max}.`;
  }
  return "";
}

/* ------------------------------------------------------------------ visual states */
function setBusy(on, ai) {
  byId("results").setAttribute("aria-busy", String(on));
  const b = byId("build");
  const t = I18N[state.lang] || I18N.en;
  b.disabled = on && ai;
  b.textContent = on && ai ? t.buildingPlan : t.buildPlan;
}

function setLocationUpdating(on, message, { mode = "air" } = {}) {
  const hero = byId("hero");
  const ind = byId("loc-indicator");
  const indText = byId("loc-indicator-text");
  const loader = byId("air-loader");
  const loaderTitle = byId("air-loader-title");
  const loaderSub = byId("air-loader-sub");
  const layoutEl = byId("main-layout");
  const geoText = byId("geo-text");
  const t = I18N[state.lang] || I18N.en;

  if (on) {
    if (hero) {
      hero.classList.remove("is-revealed");
      hero.classList.add("is-updating", "is-fetching");
    }
    if (layoutEl) layoutEl.hidden = true;
    if (loader) {
      if (loaderTitle) loaderTitle.textContent = message || (mode === "locating" ? t.locating : (t.updating || "Fetching live air quality…"));
      if (loaderSub) {
        loaderSub.textContent = mode === "locating"
          ? "Pinpointing your coordinates & nearest Indian monitors"
          : "Syncing live ground sensors, 36h forecast & local weather";
      }
      loader.hidden = false;
    }
    if (ind) {
      if (indText && message) indText.textContent = message;
      ind.hidden = true;
    }
    if (geoText) geoText.textContent = mode === "locating" ? t.locating : t.useLocation;
  } else {
    if (hero) hero.classList.remove("is-updating", "is-fetching");
    if (loader) loader.hidden = true;
    if (ind) ind.hidden = true;
    if (geoText) geoText.textContent = t.useLocation;
  }
}

function showError(title, text, retry) {
  const box = byId("error");
  fill(box, h("h2", { text: title }), h("p", { text }), retry && h("button", { type: "button", class: "btn-quiet", text: "Try again", onclick: retry }));
  box.hidden = false;
}
const hideError = () => { byId("error").hidden = true; };

function showSkeleton() {
  for (const id of ["sec-verdicts", "sec-forecast", "sec-daily"]) {
    const sec = byId(id);
    if (!sec) continue;
    const h2 = sec.querySelector("h2");
    const inner = document.createElement("div");
    inner.dataset.skeleton = "1";
    for (let i = 0; i < 3; i++) {
      const d = document.createElement("div");
      d.className = "shimmer-loading";
      d.style.cssText = `height:${i === 0 ? "2rem" : "1.1rem"};margin-bottom:.5rem;border-radius:6px;`;
      inner.appendChild(d);
    }
    if (h2 && h2.nextSibling) sec.insertBefore(inner, h2.nextSibling);
    else sec.appendChild(inner);
  }
}
function clearSkeleton() {
  document.querySelectorAll("[data-skeleton='1']").forEach((el) => el.remove());
}

async function load({ ai, message, refresh = true, background = false, planOnly = false } = {}) {
  if (!state.loc) return;
  const layoutEl = byId("main-layout");
  const resultsEl = byId("results");
  const seq = ++state.seq;
  const rBtn = byId("refresh-btn");
  if ((refresh || background) && rBtn) {
    rBtn.classList.add("is-refreshing");
    rBtn.disabled = true;
  }
  const usePlanOnly = Boolean(planOnly && state.air);
  if (!background) {
    setBusy(true, ai);
    hideError();
    if (usePlanOnly) {
      if (resultsEl) resultsEl.classList.add("is-plan-updating");
    } else {
      setLocationUpdating(true, message || I18N[state.lang]?.updating || "Fetching live air quality…", { mode: "air" });
    }
  }
  try {
    const data = await post("/api/plan", { location: state.loc, profile: readProfile(), ai, refresh });
    if (seq !== state.seq) return;
    if (ai) state.personal = true;
    const prevAqi = state.air?.current?.naqi?.value;
    Object.assign(state, { air: data.air, plan: data.plan, ai: data.ai, lastAirAt: Date.now() });
    clearSkeleton();
    renderAll({ skipHeroReveal: usePlanOnly });
    if (!background && state.user && state.savedProfiles.length) {
      maybeApplyProfileForLocation(state.loc, data.air);
    }
    const newAqi = data.air?.current?.naqi?.value;
    if (background && prevAqi != null && newAqi != null && prevAqi !== newAqi) {
      const t = I18N[state.lang] || I18N.en;
      showToast(`${t.autoUpdatedToast || "Live air data updated"}: AQI ${newAqi} (${data.air.current.naqi.category})`, "info", 3200);
    }
  } catch (e) {
    if (seq !== state.seq) return;
    clearSkeleton();
    if (background && state.air) return;
    if (layoutEl) layoutEl.hidden = false;
    if (state.loc.lat && e.message && e.message.includes("India only")) {
      state.loc = { lat: 28.6139, lon: 77.2090, name: "Delhi" };
      syncLocationUI("Delhi");
      showError("Location outside India", "Saans currently covers locations in India only. Defaulting to Delhi.");
      load({ ai, refresh: true, message: "Defaulting to Delhi…" });
      return;
    }
    if (e.status === 503 && e.body?.error === "air_data_unavailable") {
      if (!state.air) {
        byId("verdict").textContent = "Live air data isn't reachable.";
        byId("summary").textContent = "Saans won't show numbers it can't verify. Check back in a few minutes.";
      }
      showError("No live air-quality source answered",
        "Every provider failed, so there is nothing real to show for this place right now. Saans never fills the gap with made-up values.",
        () => load({ ai, refresh }));
    } else {
      showError(e.status === 429 ? "Slow down for a minute" : "Couldn't build the plan", e.message, () => load({ ai, refresh }));
    }
  } finally {
    if (seq === state.seq) {
      if (!background) {
        setBusy(false, ai);
        if (resultsEl) resultsEl.classList.remove("is-plan-updating");
        setLocationUpdating(false);
      }
      if (rBtn) {
        rBtn.classList.remove("is-refreshing");
        rBtn.disabled = false;
      }
    }
  }
}

/* ------------------------------------------------------------------ rendering */
function saveAqiHistory(air) {
  const cityId = air.location.city_id || "geo";
  const key = `saans_history_${cityId}`;
  let hist = [];
  try { hist = JSON.parse(localStorage.getItem(key) || "[]"); } catch { hist = []; }
  const today = new Date().toISOString().slice(0, 10);
  // Update or add today's entry
  const idx = hist.findIndex((e) => e.date === today);
  const entry = { date: today, aqi: air.current.naqi.value, level: air.current.naqi.level };
  if (idx >= 0) hist[idx] = entry; else hist.push(entry);
  // Keep last 7 days
  hist = hist.sort((a, b) => a.date.localeCompare(b.date)).slice(-7);
  try { localStorage.setItem(key, JSON.stringify(hist)); } catch { /* ignore */ }
  return hist;
}

function setupScrollReveal() {
  const blocks = document.querySelectorAll("#results .block:not([hidden])");
  if (!blocks.length) return;
  blocks.forEach((b, idx) => {
    b.style.setProperty("--reveal-d", `${Math.min(idx, 6) * 55}ms`);
    b.classList.add("is-visible");
  });
}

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
      h("p", { class: "psug-why", text: "Saans compares your schedule against the next 36-hour AQI curve to give tailored recommendations." })
    ));
  } else {
    fill(grid, items.map((ps) => h("article", { class: "psug-card" },
      h("span", { class: "psug-tag", text: ps.tag || "Personal" }),
      h("h3", { class: "psug-title", text: ps.title }),
      h("p", { class: "psug-detail", text: ps.detail }),
      h("p", { class: "psug-why", text: ps.why })
    )));
  }
  sec.hidden = false;
  sec.classList.remove("is-visible");
}

function renderAll({ skipHeroReveal = false } = {}) {
  const { air, plan } = state;
  const hero = byId("hero");
  const loader = byId("air-loader");
  const layoutEl = byId("main-layout");
  const resultsEl = byId("results");
  if (loader) loader.hidden = true;
  if (resultsEl) resultsEl.classList.remove("is-plan-updating");
  if (hero) {
    hero.classList.remove("is-fetching", "is-updating");
    if (!skipHeroReveal) {
      hero.classList.remove("is-revealed");
      void hero.offsetWidth;
      hero.classList.add("is-revealed");
    }
  }
  if (layoutEl) layoutEl.hidden = false;
  for (const id of ["sec-email", "sec-verdicts", "sec-forecast", "sec-daily", "sec-indoor", "sec-sustain", "sec-trail"]) {
    const el = byId(id);
    if (el) { el.hidden = false; el.classList.remove("is-visible"); }
  }
  const chatFloat = byId("chat-floating");
  if (chatFloat) chatFloat.hidden = false;
  const l = state.lang === "hi" ? "hi" : "en";
  for (const id of ["verdict", "summary", "results"]) byId(id).lang = l;
  renderHero(air, plan);
  renderAiNote();
  renderPersonalSuggestions(plan);
  renderVerdicts(plan);
  renderForecastSection(air, plan);
  renderDaily(plan);
  renderIndoor(plan);
  renderSustain(plan);
  renderTrail(air, plan);
  document.title = `${air.location.name}: AQI ${air.current.naqi.value} (${air.current.naqi.category}) – Saans`;
  // Trigger smooth staggered reveal so every loaded section animates in cleanly
  requestAnimationFrame(() => requestAnimationFrame(setupScrollReveal));
}

function describeSource(air) {
  const s = air.source, when = s.age_minutes != null ? `updated ${ago(s.age_minutes)}` : "";
  if (state.lang === "hi") {
    if (s.kind === "measured") {
      const near = s.nearest_km != null ? `, निकटतम ${s.nearest_km} किमी दूर` : "";
      return `${s.stations} मॉनिटर रिपोर्ट कर रहे हैं${near}; ${when} • हर 5 मिनट में ऑटो-अपडेट`;
    }
    return `कोई लाइव मॉनिटर उपलब्ध नहीं था। यह CAMS वायुमंडलीय मॉडल का अनुमान है, ${when} • हर 5 मिनट में ऑटो-अपडेट`;
  }
  if (s.kind === "measured") {
    const near = s.nearest_km != null ? `, nearest ${s.nearest_km} km away` : "";
    return `${plural(s.stations, "monitor")} reporting${near}; ${when} • auto-updates every 5 min`;
  }
  return `No live monitor was reachable. These values come from the CAMS model, ${when} • auto-updates every 5 min`;
}

function skySvg(sky) {
  const mk = (paths) => s("svg", {
    width: 16, height: 16, viewBox: "0 0 24 24", fill: "none",
    stroke: "currentColor", "stroke-width": 2.1, "stroke-linecap": "round", "stroke-linejoin": "round",
    "aria-hidden": "true"
  }, paths.map(([tag, attrs]) => s(tag, attrs)));
  if (sky === "sunny") {
    return mk([["circle", { cx: 12, cy: 12, r: 4 }], ["path", { d: "M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" }]]);
  }
  if (sky === "clear_night") {
    return mk([["path", { d: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" }]]);
  }
  if (sky === "rain") {
    return mk([["path", { d: "M4 14.9A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.24" }], ["path", { d: "M16 14v6m-8-6v6m4-4v6" }]]);
  }
  if (sky === "storm") {
    return mk([["path", { d: "M6 16.3A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 .5 8.97" }], ["path", { d: "m13 12-3 5h4l-3 5" }]]);
  }
  if (sky === "fog") {
    return mk([["path", { d: "M4 14.9A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.24" }], ["path", { d: "M5 19h14M7 22h10" }]]);
  }
  if (sky === "partly_cloudy") {
    return mk([["path", { d: "M12 2v2m-7.07.93 1.41 1.41M20 12h2m-2.93-7.07-1.41 1.41" }], ["path", { d: "M15.94 12.1A4 4 0 0 0 9.5 8.6" }], ["path", { d: "M17.5 21H9a4.5 4.5 0 0 1-.89-8.91 5.5 5.5 0 0 1 10.67 1.24A3.5 3.5 0 0 1 17.5 21Z" }]]);
  }
  // cloudy / default
  return mk([["path", { d: "M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z" }]]);
}

function renderHero(air, plan) {
  const n = air.current.naqi, c = air.current;
  const wx = air.weather || {};
  const t = I18N[state.lang] || I18N.en;
  const heroEl = byId("hero");
  heroEl.dataset.level = n.level;
  if (wx.sky) heroEl.dataset.sky = wx.sky;
  else delete heroEl.dataset.sky;
  if (particleSystem) {
    particleSystem.setLevel(n.level);
    particleSystem.setSky(wx.sky || "");
  }

  const skyPill = byId("sky-pill");
  if (skyPill) {
    const skyKey = wx.sky || "";
    const condLabel = (skyKey && t.skyLabels?.[skyKey]) || wx.condition || "";
    const dateStr = fmtDate(air.fetched_at || air.source?.observed_at);
    const parts = [];
    if (skyKey) parts.push(h("span", { class: "sky-ico" }, skySvg(skyKey)));
    if (condLabel) parts.push(h("strong", { text: condLabel }));
    if (wx.precipitation_mm != null && wx.precipitation_mm > 0) {
      parts.push(h("span", { class: "sky-date", text: `${wx.precipitation_mm} mm` }));
    }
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

  // Smooth AQI number count-up + CSS-eased arc sweep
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

  // Breathing score badge
  const bBadge = byId("breathing-badge");
  if (bBadge && plan.breathing_score != null) {
    bBadge.textContent = `${t.breathingScore}: ${plan.breathing_score}/100`;
    bBadge.hidden = false;
  }

  // Weather telemetry cards (separate dedicated dock under AQI ring)
  const wxStrip = byId("weather-strip");
  if (wxStrip) {
    const wxSvg = (dPaths) => s("svg", {
      width: 16, height: 16, viewBox: "0 0 24 24", fill: "none",
      stroke: "currentColor", "stroke-width": 2.2, "stroke-linecap": "round", "stroke-linejoin": "round",
      "aria-hidden": "true"
    }, dPaths.map((d) => s("path", { d })));
    const makeWxCard = (cls, dPaths, val, lbl) => h("div", { class: `weather-card ${cls}` },
      h("span", { class: "wx-ico" }, wxSvg(dPaths)),
      h("strong", { class: "wx-val", text: val }),
      h("span", { class: "wx-lbl", text: lbl }));
    const cards = [];
    if (wx.temp_c != null) {
      cards.push(makeWxCard("wx-temp", ["M14 14.76V3.5a2.5 2.5 0 0 0-5 0v11.26a4.5 4.5 0 1 0 5 0Z"],
        `${Math.round(wx.temp_c)}°C`, t.wxTemp || "Temp"));
    }
    if (wx.humidity != null) {
      cards.push(makeWxCard("wx-hum", ["M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"],
        `${Math.round(wx.humidity)}%`, t.wxHumidity || "Humidity"));
    }
    if (wx.wind_kmh != null) {
      cards.push(makeWxCard("wx-wind", ["M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2", "M9.6 4.6A2 2 0 1 1 11 8H2", "M12.6 19.4A2 2 0 1 0 14 16H2"],
        `${Math.round(wx.wind_kmh)} km/h`, t.wxWind || "Wind"));
    }
    fill(wxStrip, cards);
    wxStrip.hidden = cards.length === 0;
  }

  const measured = air.source.kind === "measured";
  fill(byId("freshness"),
    h("span", { class: `badge ${measured ? "measured" : "model"}`, text: measured ? t.liveMonitors : t.modelEstimate }),
    h("span", { text: describeSource(air) }));

  const pm = (k) => air.components[k] === "measured" ? "measured" : "model";
  const items = [
    ["PM2.5", c.pm25, pm("pm25")],
    ["PM10", c.pm10, pm("pm10")],
    ["NO₂", c.no2, "model"],
    ["O₃", c.o3, "model"],
    ["SO₂", c.so2, "model"],
    ["CO", c.co, "model"],
  ].filter(([, v]) => v != null);
  fill(byId("pollutants"), items.map(([k, v, src]) => {
    const isDom = n.dominant === k;
    return h("li", { class: `pollutant-card${isDom ? " is-dominant" : ""}` },
      h("div", { class: "p-top" },
        h("span", { class: "k", text: k }),
        h("span", { class: `p-src ${src}`, text: src })),
      h("strong", { class: "v", text: num(v) }),
      h("span", { class: "u", text: "µg/m³" }));
  }));

  fill(byId("facts"),
    h("div", {}, h("dt", { text: `≈${plan.cigarettes}` }), h("dd", { text: `${plan.cigarettes} ${t.cigsSuffix}` })),
    plan.pm25_vs_who && h("div", {}, h("dt", { text: `${plan.pm25_vs_who}×` }), h("dd", { text: t.whoSuffix })));

  // keep the search input & quick-pick chips in sync with resolved location
  syncLocationUI(air.location.name);

  // AQI Band Progress indicator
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

  // 7-day AQI History Sparkline
  const hist = saveAqiHistory(air);
  const sparkWrap = byId("sparkline-wrap");
  if (sparkWrap && hist.length >= 2) {
    const W = 80, H = 28;
    const vals = hist.map((e) => e.aqi);
    const minV = Math.min(...vals), maxV = Math.max(...vals);
    const range = maxV - minV || 1;
    const pts = hist.map((e, i) => {
      const x = (i / (hist.length - 1)) * W;
      const y = H - ((e.aqi - minV) / range) * (H - 4) - 2;
      return { x, y, aqi: e.aqi, level: e.level, date: e.date };
    });
    const pathD = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
    const lastPt = pts[pts.length - 1];
    const svgNS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("width", W); svg.setAttribute("height", H);
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("class", "sparkline-svg");
    svg.setAttribute("aria-label", `7-day AQI history from ${vals[0]} to ${vals[vals.length - 1]}`);
    const pathEl = document.createElementNS(svgNS, "path");
    pathEl.setAttribute("d", pathD); pathEl.setAttribute("fill", "none");
    pathEl.setAttribute("stroke", "var(--c, #F2C500)"); pathEl.setAttribute("stroke-width", "2");
    pathEl.setAttribute("stroke-linecap", "round"); pathEl.setAttribute("stroke-linejoin", "round");
    pathEl.setAttribute("opacity", "0.9");
    svg.appendChild(pathEl);
    pts.forEach((p) => {
      const dot = document.createElementNS(svgNS, "circle");
      dot.setAttribute("cx", p.x.toFixed(1)); dot.setAttribute("cy", p.y.toFixed(1));
      dot.setAttribute("r", p === lastPt ? "3.5" : "2.5");
      dot.setAttribute("fill", p === lastPt ? "var(--c, #F2C500)" : "var(--surface, #fff)");
      dot.setAttribute("stroke", "var(--c, #F2C500)"); dot.setAttribute("stroke-width", "1.5");
      svg.appendChild(dot);
    });
    fill(sparkWrap, h("span", { text: t.trend7d }), svg);
    sparkWrap.hidden = false;
  } else if (sparkWrap) {
    sparkWrap.hidden = true;
  }

  checkAlert(air, plan);
}

const { syncAlertsUI, showToast, checkAlert, bindAlertButton } = createAlertController(state);

const {
  renderSavedProfiles,
  renderAuthUI,
  chooseInitialSavedProfile,
  activateSavedProfile,
  maybeApplyProfileForLocation,
  setSheetMsg,
  setStatusMsg,
  setDashLocation,
  startNewDashboardProfile,
  renderProfileDashboard,
  initDashboardHandlers,
} = createProfileManager({
  state,
  post,
  del,
  fmtTime,
  readProfile,
  writeProfileFromServer,
  syncLocationUI,
  syncCommute,
  validateForm,
  findMatchingProfile,
  showToast,
  load,
  getSelectedLabel: () => currentSelectedLabel,
});

function renderAiNote() {
  const ai = state.ai || {};
  let t;
  if (ai.used) t = `Personalized wording by Gemini (${ai.model}) in ${LANG_NAMES[ai.lang] || "English"}. Every number comes from Saans's rule engine.`;
  else if (ai.reason === "skipped") t = state.user ? "Signed in: switch saved locations in the sidebar, or open Profile Dashboard to manage your details." : "General plan shown for guests. Sign in with Google or adjust Household below.";
  else if (ai.reason === "no_key") t = "Gemini isn't configured on this server, so the plan uses Saans's built-in rules.";
  else t = "Gemini didn't respond, so this plan uses Saans's built-in rules. Press Build my plan to retry.";
  byId("ai-note").textContent = t;
}

const GLYPH = { go: "✓", limit: "!", avoid: "✕" };
function renderVerdicts(plan) {
  const t = I18N[state.lang] || I18N.en;
  fill(byId("verdicts"), plan.verdicts.map((v) => {
    const label = t.verdictLabels?.[v.id] || v.label;
    const statusText = t.status?.[v.status] || cap(v.status);
    const whyEl = v.why
      ? h("details", { class: "verdict-why", open: true },
          h("summary", { text: t.whyLabel || "Why?" }),
          h("p", { class: "why", text: v.why }))
      : null;
    return h("li", {},
      h("span", { class: `status ${v.status}` }, h("span", { "aria-hidden": "true", text: GLYPH[v.status] + " " }), statusText),
      h("div", {}, h("h3", { text: label }), h("p", { text: v.detail }), ...(whyEl ? [whyEl] : [])));
  }));
  fill(byId("watch"), plan.watch_out.map((w) => h("li", { text: w })));
}

function renderForecastSection(air, plan) {
  const bw = plan.best_window;
  const t = I18N[state.lang] || I18N.en;
  fill(byId("best"), bw
    ? [h("strong", { text: `${t.cleanestWindow}: ${bw.label}${bw.tomorrow ? " tomorrow" : ""}` }), `, around AQI ${bw.aqi} (${bw.category}). Best slot for exercise and for airing the house.`]
    : t.noCleanerWindow);
  const readout = byId("readout");
  readout.textContent = t.hoverDetails || "Hover or tap a bar for details.";
  let active = null;

  let tooltip = document.getElementById("forecast-float-tip");
  if (!tooltip) {
    tooltip = document.createElement("div");
    tooltip.id = "forecast-float-tip";
    tooltip.className = "forecast-tooltip";
    document.body.appendChild(tooltip);
  }
  const forecastHost = byId("forecast");
  let tipTimer = null;
  const hideTooltip = () => {
    if (tipTimer) { clearTimeout(tipTimer); tipTimer = null; }
    tooltip.classList.remove("visible");
  };
  if (!forecastHost.dataset.tipBound) {
    forecastHost.dataset.tipBound = "1";
    forecastHost.addEventListener("pointermove", (e) => {
      if (e.pointerType === "touch" || !tooltip.classList.contains("visible")) return;
      tooltip.style.left = `${Math.max(8, Math.min(e.clientX + 14, window.innerWidth - tooltip.offsetWidth - 10))}px`;
      tooltip.style.top = `${Math.max(8, e.clientY - 46)}px`;
    });
    forecastHost.addEventListener("pointerleave", hideTooltip);
    window.addEventListener("scroll", hideTooltip, { passive: true });
    window.addEventListener("touchmove", hideTooltip, { passive: true });
    document.addEventListener("pointerdown", (e) => {
      if (!forecastHost.contains(e.target)) hideTooltip();
    }, { passive: true });
  }

  renderForecast(forecastHost, air.hourly, bw, (text, bar) => {
    readout.textContent = text;
    active?.classList.remove("active"); active = bar; bar.classList.add("active");
    tooltip.textContent = text;
    tooltip.classList.add("visible");
    const rect = bar.getBoundingClientRect();
    if (rect) {
      tooltip.style.left = `${Math.max(8, Math.min(rect.left, window.innerWidth - tooltip.offsetWidth - 10))}px`;
      tooltip.style.top = `${Math.max(8, rect.top - 48)}px`;
    }
    if (tipTimer) clearTimeout(tipTimer);
    if (window.matchMedia("(pointer: coarse)").matches) {
      tipTimer = setTimeout(hideTooltip, 2200);
    }
  });
  renderLegend(byId("legend"));
  renderTable(byId("forecast-table"), air.hourly);
}

function renderDaily(plan) {
  fill(byId("daily"), plan.daily.map((d) => h("article", { class: `slot lv-${d.level}` },
    h("h3", { text: cap(d.slot) }),
    h("p", { class: "win-t", text: d.window }),
    h("span", { class: "chip", text: `AQI ${d.aqi}, ${d.category}` }),
    h("p", { class: "action", text: d.action }),
    h("p", { class: "why", text: d.why }))));
}

function renderIndoor(plan) {
  fill(byId("tips"), plan.indoor.tips.map((t) => h("li", {}, h("b", { text: t.tip }), h("p", { class: "why", text: t.why }))));
  renderSizer(byId("sizer"), readProfile().home);
}

function renderSizer(host, home) {
  const t = I18N[state.lang] || I18N.en;
  const field = (id, label, val, min, max, step) => h("label", { class: "field" }, h("span", { text: label }),
    h("input", { id, type: "number", value: val, min, max, step, inputmode: "decimal" }));
  const fillBar = h("div", { class: "meter-fill" });
  const mark = h("div", { class: "meter-mark" }, h("span", { text: "target 5" }));
  const meter = h("div", { class: "meter", role: "img", "aria-label": "Air changes per hour compared with the target of 5" }, fillBar, mark);
  mark.style.left = `${(5 / 8) * 100}%`;
  const out = h("p", { class: "sizer-out", "aria-live": "polite" });
  fill(host, h("h3", { text: t.purifierCheck }),
    h("div", { class: "sizer-in" },
      field("sz-sqft", t.roomSqFt || "Room (sq ft)", home.room_sqft ?? 160, 40, 2000, 10),
      field("sz-ceil", t.ceilingFt || "Ceiling (ft)", home.ceiling_ft ?? 9, 7, 16, 0.5),
      field("sz-cadr", t.yourCadr || "Your CADR (CFM)", home.purifier_cadr_cfm ?? 0, 0, 1200, 10)),
    meter, out);
  const update = () => {
    const v = (id) => Math.max(Number(byId(id).value) || 0, 0);
    const volCuFt = v("sz-sqft") * v("sz-ceil"), cadrCfm = v("sz-cadr");
    if (volCuFt <= 0) { out.textContent = "Enter the room size in sq ft to see what you need."; return; }
    const needCfm = Math.ceil(((volCuFt * 5) / 60) / 5) * 5;
    const ach = (cadrCfm * 60) / volCuFt;
    fillBar.style.width = `${Math.min(ach / 8, 1) * 100}%`;
    fillBar.className = `meter-fill lv-${cadrCfm === 0 ? 4 : ach >= 5 ? 0 : ach >= 3 ? 2 : 4}`;
    out.textContent = cadrCfm === 0
      ? `A ${volCuFt.toFixed(0)} cu ft room needs a purifier of about ${needCfm} CFM (cu ft/min) CADR to reach 5 air changes per hour.`
      : ach >= 5 ? `Strong: your purifier gives about ${ach.toFixed(1)} air changes per hour in this ${volCuFt.toFixed(0)} cu ft room.`
      : `${ach >= 3 ? "Okay" : "Undersized"}: about ${ach.toFixed(1)} air changes per hour. Aim for 5, which means roughly ${needCfm} CFM for this ${volCuFt.toFixed(0)} cu ft room.`;
  };
  $$("input", host).forEach((i) => i.addEventListener("input", update));
  update();
}

function renderSustain(plan) {
  const c = plan.sustainable.commute;
  const rows = [];
  if (c.applicable) {
    const top = Math.max(c.weekly_kg, 0.1);
    const bar = (label, kg, extra, now) => h("div", { class: `cbar${now ? " now" : ""}` },
      h("span", { class: "lab", text: label }),
      h("div", { class: "track", "aria-hidden": "true" }, Object.assign(h("div", { class: "fill" }), {})),
      h("span", { class: "val", text: `${kg} kg${extra}` }));
    rows.push(h("h3", { text: "Your weekly commute emissions" }));
    const now = bar(`${c.label} (now)`, c.weekly_kg, "", true);
    now.querySelector(".fill").style.width = "100%";
    rows.push(now);
    c.alternatives.forEach((a) => {
      const r = bar(a.label, a.weekly_kg, ` (−${a.saved_pct}%)`, false);
      r.querySelector(".fill").style.width = `${Math.max((a.weekly_kg / top) * 100, 1)}%`;
      rows.push(r);
    });
  } else {
    rows.push(h("p", { class: "why", text: "No commute entered. Add a distance and days per week in your household details to see how much CO₂ each alternative would save." }));
  }
  fill(byId("commute-bars"), rows);
  fill(byId("swaps"), plan.sustainable.swaps.map((s) => h("li", {}, h("b", { text: s.title }), h("span", { class: "impact", text: s.impact }), h("p", { class: "why", text: s.why }))));
  byId("co2-note").textContent = plan.sustainable.note + " Figures are kg of CO₂ per week for your round trips.";
}

function renderTrail(air, plan) {
  const rows = air.attempts.map((a) => h("li", {},
    h("span", { class: "st", text: PROVIDERS[a.provider] || a.provider }),
    h("span", { class: a.ok ? "ok" : "bad", text: a.ok ? "answered" : `not used: ${a.reason}` })));
  rows.push(h("li", {}, h("span", { class: "st", text: "Current reading" }),
    h("span", { text: `${air.source.name}, observed ${fmtTime(air.source.observed_at)}.` })));
  if (air.bias_factor) rows.push(h("li", {}, h("span", { class: "st", text: "Forecast" }),
    h("span", { text: `Model forecast scaled by ×${air.bias_factor} to match what live monitors read right now.` })));
  else rows.push(h("li", {}, h("span", { class: "st", text: "Forecast" }), h("span", { text: "Raw CAMS model output." })));
  const w = air.weather;
  if (w) rows.push(h("li", {}, h("span", { class: "st", text: "Weather" }),
    h("span", { text: `${num(w.temp_c)} °C, humidity ${num(w.humidity)}%, wind ${num(w.wind_kmh)} km/h.` })));
  fill(byId("trail"), rows);
  byId("disclaimer").textContent = plan.disclaimer;
}

/* ------------------------------------------------------------------ chat */
const { ask, initChatUI } = createChatController({ state, post, readProfile });

const { loadBoard, renderBoard, initBoardHandlers, isBoardAsc, shouldAutoRefreshBoard } = createBoardController({
  state,
  api,
  fmtTime,
  cap,
  syncLocationUI,
  load,
  autoRefreshMs: AUTO_REFRESH_MS,
});

const { detectLocation } = createLocationDetector({
  state,
  api,
  syncLocationUI,
  setLocationUpdating,
  showError,
  hideError,
  load,
});
function renderSources() {
  const sv = state.cfg?.services || {};
  const gg = state.cfg?.google || {};
  const row = (name, text, on, onLabel = "connected") => h("li", {},
    h("div", { class: "src-head" },
      h("b", { text: name }),
      h("span", { class: `state${on === true ? " is-on" : ""}`, text: on === true ? onLabel : on === false ? "key not set" : "" })),
    h("p", { text }));
  fill(byId("sources"),
    row("OpenAQ ground monitors", "Aggregates CPCB and partner reference monitors (~30 km radius). Tried first for live PM2.5 and PM10.", sv.openaq),
    row("CPCB real-time AQI via data.gov.in", "Official Indian monitoring station averages. Used automatically if OpenAQ has no fresh reading.", sv.cpcb),
    row("Open-Meteo CAMS + MET Norway Weather", "Atmospheric model for 36-hour PM2.5 forecast, gases (NO₂, O₃, SO₂, CO), plus resilient weather telemetry.", true, "always on"),
    row("Google Gemini AI", "Crafts clear bilingual explanations, safety rationales, and Ask Saans chat answers strictly from verified facts.", sv.gemini),
    row("Google Sign-In & Google Sheets", "Stores user profiles, multi-location environments, and email alert rules securely in your spreadsheet.", Boolean(gg.auth_enabled && gg.sheets_enabled)),
    row("Direct Email Delivery (Brevo / SMTP)", "Sends 1-click and automated scheduled air quality reports via HTTPS API or SMTP.", Boolean(sv.smtp)));
}

/* ------------------------------------------------------------------ routing + language */
function applyLanguage(lang) {
  const t = I18N[lang] || I18N.en;
  // Nav
  const navA = $$(".nav a");
  if (navA[0]) navA[0].textContent = t.navAir;
  if (navA[1]) navA[1].textContent = t.navIndia;
  if (navA[2]) navA[2].textContent = t.navProfile || "Profile";
  if (navA[3]) navA[3].textContent = t.navAbout;

  // Section headers
  const setTxt = (id, str) => { const el = byId(id); if (el) el.textContent = str; };
  setTxt("h-verdicts", t.whatIsSafe);
  setTxt("h-forecast", t.next36);
  setTxt("h-daily", t.yourDay);
  setTxt("h-indoor", t.indoorAir);
  setTxt("h-sustain", t.lowerEmission);
  setTxt("h-chat", t.askSaans);
  setTxt("h-trail", t.sourcesTitle);
  setTxt("geo-text", t.useLocation);
  setTxt("build", t.buildPlan);

  // Household
  const setup = byId("setup");
  const setupSumm = $("summary", setup);
  if (setupSumm) setupSumm.textContent = t.household;
  const hint = byId("household-hint");
  if (hint) hint.textContent = t.householdHint;
  const legends = $$("fieldset legend", setup);
  if (legends[0]) legends[0].textContent = t.extraCare;
  if (legends[1]) legends[1].textContent = t.commuteLegend;
  if (legends[2]) legends[2].textContent = t.homeLegend;
  const memberLabels = { children: t.children, seniors: t.seniors, respiratory: t.respiratory, pregnant: t.pregnant };
  $$('input[name="members"]', setup).forEach((inp) => {
    const labelEl = inp.closest("label");
    if (labelEl && memberLabels[inp.value]) {
      const txtNode = [...labelEl.childNodes].find((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
      if (txtNode) txtNode.textContent = ` ${memberLabels[inp.value]}`;
      else labelEl.append(document.createTextNode(` ${memberLabels[inp.value]}`));
    }
  });
  const setFieldLabel = (inputId, text) => {
    const sp = byId(inputId)?.closest("label")?.querySelector("span");
    if (sp && text) sp.textContent = text;
  };
  setFieldLabel("commute-mode", t.commuteHow);
  setFieldLabel("commute-km", t.commuteKm);
  setFieldLabel("commute-days", t.commuteDays);
  setFieldLabel("home-sqft", t.mainRoom);
  setFieldLabel("home-ceil", t.ceilingHeight);
  setFieldLabel("home-cadr", t.cadr);

  // Header/hero controls
  const citySearch = byId("city-search");
  if (citySearch && t.searchPlaceholder) citySearch.placeholder = t.searchPlaceholder;
  const boardSearch = byId("board-search");
  if (boardSearch && t.filterCitiesPlaceholder) boardSearch.placeholder = t.filterCitiesPlaceholder;
  setTxt("h-email", state.lang === "hi" ? (t.emailTitle || "ईमेल से विस्तृत रिपोर्ट भेजें") : "Email detailed report");
  setTxt("email-sub", state.lang === "hi" ? (t.emailSub || "आज का AQI, सलाह और पूर्वानुमान एक क्लिक में ईमेल करें।") : "Send live AQI, personalized suggestions & forecast in one click.");
  const friendEmail = byId("friend-email");
  if (friendEmail) friendEmail.placeholder = state.lang === "hi" ? (t.emailPlaceholder || "किसी और का ईमेल लिखें…") : "Send to another email (e.g. friend@gmail.com)";
  setTxt("send-email-btn", state.lang === "hi" ? "भेजें" : "Send");
  syncAlertsUI();
  setTxt("refresh-text", t.refreshBtn || "Refresh");
  setTxt("board-refresh-text", t.refreshBtn || "Refresh");
  setTxt("share-card", t.saveCard || "Save AQI card");

  // Chat placeholder & chips
  const chatInput = byId("chat-q");
  if (chatInput) chatInput.placeholder = t.chatPlaceholder;
  setTxt("chat-send", t.ask);
  fill(byId("chips"), t.chips.map((c) => h("button", { type: "button", class: "ex", text: c, onclick: () => ask(c) })));

  // Share & sort
  setTxt("share", t.copyBrief);
  const bSort = byId("board-sort");
  if (bSort) bSort.textContent = isBoardAsc() ? t.showWorstFirst : t.showCleanestFirst;

  renderSavedProfiles();
  if (state.plan) renderAll();
}

function route(first) {
  const valid = ["air", "india", "profile", "about"];
  const v = valid.includes(location.hash.slice(1)) ? location.hash.slice(1) : "air";
  for (const name of valid) {
    const el = byId(`view-${name}`);
    if (el) el.hidden = name !== v;
  }
  $$(".nav a").forEach((a) => (a.dataset.view === v ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  if (v === "india") loadBoard();
  if (v === "profile") {
    renderProfileDashboard();
    if (!state.dashLoc && state.user) startNewDashboardProfile();
  }
  if (v === "about" && state.cfg) renderSources();
  if (!first) {
    const focusMap = { air: "verdict", india: "h-india", profile: "h-profile", about: "h-about" };
    byId(focusMap[v])?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

const isNarrow = () => window.matchMedia("(max-width: 979px)").matches;
function applyPersona(p) {
  const t = I18N[state.lang] || I18N.en;
  writeProfile(p.p);
  const matched = (state.cfg?.cities || []).find((c) => c.id === p.city);
  state.userPickedLoc = true;
  state.loc = { city: p.city, name: matched?.name || cap(p.city) };
  syncLocationUI(state.loc.name);
  byId("form-error").hidden = true;
  if (isNarrow()) byId("setup").open = false;
  load({ ai: true, message: `${t.updating}` });
}

function setupScrollHeader() {
  let lastScrollY = window.scrollY || 0;
  window.addEventListener("scroll", () => {
    const topEl = $(".top");
    if (!topEl) return;
    const y = window.scrollY || 0;
    if (y <= 20) { topEl.classList.remove("is-hidden"); lastScrollY = y; return; }
    if (Math.abs(y - lastScrollY) < 8) return;
    if (y > lastScrollY && y > 84) topEl.classList.add("is-hidden");
    else if (y < lastScrollY) topEl.classList.remove("is-hidden");
    lastScrollY = y;
  }, { passive: true });
}

function setupGoogleAuth() {
  const cid = state.cfg?.google?.client_id;
  const gWrap = byId("google-signin-btn");
  const pgWrap = byId("profile-google-signin");
  if (!cid || !gWrap || state.user) return;
  let tries = 0;
  const tryInit = () => {
    if (window.google?.accounts?.id) {
      window.google.accounts.id.initialize({
        client_id: cid,
        callback: async (resp) => {
          if (!resp?.credential) return;
          try {
            const auth = await post("/api/auth/google", { credential: resp.credential });
            state.user = auth.user;
            state.account = auth.account || null;
            state.savedProfiles = auth.profiles || [];
            state.sheetsEnabled = Boolean(auth.sheets_enabled);
            renderAuthUI();
            startNewDashboardProfile();
            showToast(`Signed in as ${state.account?.display_name || state.user.name || state.user.email}`, "on", 2600);
            if (auth.warning) setSheetMsg(auth.warning, false);
            if (state.savedProfiles.length) {
              const chosen = chooseInitialSavedProfile();
              if (chosen) activateSavedProfile(chosen);
            } else {
              state.personal = true;
              if (state.loc && !state.userPickedLoc) load({ ai: true, refresh: false, message: "Loading your personalized plan…" });
              else { state.userPickedLoc = false; detectLocation(true); }
            }
          } catch (err) {
            showToast(err.message || "Google Sign-In failed.", "off", 3600);
          }
        },
      });
      const isMobile = window.matchMedia("(max-width: 640px)").matches;
      const themeVal = document.documentElement.dataset.theme === "dark" ? "filled_black" : "outline";
      fill(gWrap);
      window.google.accounts.id.renderButton(gWrap, isMobile
        ? { type: "icon", theme: themeVal, size: "medium", shape: "circle" }
        : { type: "standard", theme: themeVal, size: "medium", shape: "pill", text: "signin_with" });
      if (pgWrap) {
        fill(pgWrap);
        window.google.accounts.id.renderButton(pgWrap, {
          type: "standard", theme: themeVal, size: "large", shape: "pill", text: "signin_with",
        });
      }
      renderAuthUI();
      return;
    }
    if (++tries < 20) setTimeout(tryInit, 250);
  };
  tryInit();
}

function setupAutoRefresh() {
  const maybeAutoUpdate = () => {
    if (document.hidden || !navigator.onLine) return;
    const now = Date.now();
    if (now - state.lastAutoTryAt < 20 * 1000) return;
    if (state.loc && state.air && state.lastAirAt && now - state.lastAirAt >= AUTO_REFRESH_MS) {
      if (byId("results")?.getAttribute("aria-busy") !== "true") {
        state.lastAutoTryAt = now;
        load({ ai: state.personal, refresh: true, background: true, message: I18N[state.lang]?.autoRefresh || "Auto-refreshing air quality…" });
      }
    }
    if (shouldAutoRefreshBoard(now)) {
      state.lastAutoTryAt = now;
      loadBoard(true);
    }
  };
  setInterval(maybeAutoUpdate, 15 * 1000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) maybeAutoUpdate(); });
  window.addEventListener("focus", maybeAutoUpdate);
  window.addEventListener("online", maybeAutoUpdate);
}

/* ------------------------------------------------------------------ init */
async function init() {
  particleSystem = createParticleSystem(byId("air-particles"));
  byId("theme").setAttribute("aria-label", `Switch to ${document.documentElement.dataset.theme === "dark" ? "light" : "dark"} theme`);
  byId("theme").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("saans-theme", next); } catch { /* ignore */ }
    byId("theme").setAttribute("aria-label", `Switch to ${next === "dark" ? "light" : "dark"} theme`);
    if (particleSystem && state.air) particleSystem.setLevel(state.air.current.naqi.level);
  });

  $$(".seg button").forEach((b) => b.addEventListener("click", () => {
    if (state.lang === b.dataset.lang) return;
    state.lang = b.dataset.lang;
    $$(".seg button").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
    applyLanguage(state.lang);
    if (state.plan) load({ ai: true, refresh: false, planOnly: true, message: I18N[state.lang]?.updating || "Updating language…" });
  }));
  window.addEventListener("hashchange", () => { $(".top")?.classList.remove("is-hidden"); route(false); });
  route(true);
  setupScrollHeader();

  try { state.cfg = await api("/api/config"); }
  catch (e) { showError("Saans couldn't start", e.message, () => location.reload()); byId("verdict").textContent = "Can't reach the server."; return; }

  const syncTopOffset = () => {
    const hdr = $(".top");
    if (hdr) document.documentElement.style.setProperty("--top-h", `${Math.ceil(hdr.getBoundingClientRect().height) + 12}px`);
  };
  syncTopOffset();
  window.addEventListener("resize", syncTopOffset);
  if (typeof ResizeObserver !== "undefined" && $(".top")) new ResizeObserver(syncTopOffset).observe($(".top"));

  state.sheetsEnabled = Boolean(state.cfg?.google?.sheets_enabled);
  try {
    const authMe = await api("/api/auth/me");
    state.user = authMe.user || null;
    state.account = authMe.account || null;
    state.savedProfiles = authMe.profiles || [];
    state.sheetsEnabled = Boolean(authMe.sheets_enabled ?? state.sheetsEnabled);
    if (authMe.warning && state.user) setSheetMsg(authMe.warning, false);
  } catch { /* guest fallback */ }
  renderAuthUI();
  setupGoogleAuth();

  const triggerFallbackSignIn = () => {
    if (!state.cfg?.google?.client_id) { showToast("Add GOOGLE_CLIENT_ID in .env to enable Google Sign-In.", "off", 4200); return; }
    if (window.google?.accounts?.id) window.google.accounts.id.prompt();
    else showToast("Google Sign-In script is still loading. Try again in a second.", "off", 3000);
  };
  byId("auth-signin-fallback")?.addEventListener("click", triggerFallbackSignIn);
  byId("profile-signin-fallback")?.addEventListener("click", triggerFallbackSignIn);
  byId("user-profile-link")?.addEventListener("click", () => { location.hash = "#profile"; });

  const handleLogout = async () => {
    try { await post("/api/auth/logout", {}); } catch { /* ignore */ }
    Object.assign(state, { user: null, account: null, savedProfiles: [], activeProfileId: null, activeEnv: null, dashEditId: null, timerEditId: null, autoMatchedLocKey: "", userPickedLoc: false, personal: false });
    try { localStorage.removeItem("saans_active_profile_id"); } catch { /* ignore */ }
    setSheetMsg("", true); setStatusMsg("account-msg", "", true); setStatusMsg("dash-msg", "", true);
    renderAuthUI(); setupGoogleAuth();
    showToast("Signed out — fetching current location.", "info", 2400);
    detectLocation(true);
  };
  byId("logout-btn")?.addEventListener("click", handleLogout);
  byId("prof-logout-btn")?.addEventListener("click", handleLogout);

  initChatUI();
  initDashboardHandlers();
  initBoardHandlers();
  initShareHandlers({ state, post, readProfile, showToast, fmtTime, num });
  bindAlertButton();

  syncLocationUI("");
  fill(byId("commute-mode"), state.cfg.commute_modes.map((m) => h("option", { value: m.id, text: m.label })));
  byId("commute-mode").value = "car";
  const dashModeEl = byId("dash-commute-mode");
  if (dashModeEl) { fill(dashModeEl, state.cfg.commute_modes.map((m) => h("option", { value: m.id, text: m.label }))); dashModeEl.value = "car"; }
  startNewDashboardProfile();
  fill(byId("examples"), PERSONAS.map((p) => h("button", { type: "button", class: "ex", text: p.label, onclick: () => applyPersona(p) })));
  fill(byId("chips"), I18N.en.chips.map((c) => h("button", { type: "button", class: "ex", text: c, onclick: () => ask(c) })));
  if (isNarrow()) byId("setup").open = false;
  if (location.hash === "#about") renderSources();

  byId("commute-mode").addEventListener("change", syncCommute);
  byId("geo").addEventListener("click", () => detectLocation(false));
  byId("refresh-btn")?.addEventListener("click", () => load({ ai: state.personal, refresh: true, message: (I18N[state.lang] || I18N.en).refreshing || "Refreshing live air data…" }));
  byId("profile-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const err = validateForm(), box = byId("form-error");
    box.hidden = !err; box.textContent = err;
    if (err) return;
    if (isNarrow()) { byId("setup").open = false; byId("results").scrollIntoView({ behavior: "smooth" }); }
    load({ ai: true, refresh: !state.air, planOnly: Boolean(state.air) });
  });
  byId("share").addEventListener("click", async () => {
    const { air, plan } = state; if (!air) return;
    const n = air.current.naqi, msg = byId("share-msg");
    const text = `Saans, ${air.location.name}, ${fmtTime(air.source.observed_at)}\nAQI ${n.value} (${n.category}). ${plan.headline}\n${plan.summary}\nMask: ${plan.mask.text}`;
    try { if (navigator.share) await navigator.share({ title: "Today's air", text }); else { await navigator.clipboard.writeText(text); msg.textContent = (I18N[state.lang] || I18N.en).copied; } }
    catch { msg.textContent = "Couldn't copy. Select the summary text instead."; }
  });

  writeProfile({ members: [], mode: "car", km: 10, days: 5, sqft: 160, ceil: 9, cadr: 0 });
  if (state.user && state.savedProfiles.length) {
    const initialSp = chooseInitialSavedProfile();
    if (initialSp) activateSavedProfile(initialSp); else detectLocation(true);
  } else {
    if (state.user) state.personal = true;
    detectLocation(true);
  }

  bindCityCombobox(byId("city-search"), byId("city-suggestions"), {
    idPrefix: "city-opt", getSelectedLabel: () => currentSelectedLabel,
    onSelect: (place, displayName) => { state.userPickedLoc = true; state.loc = { lat: place.lat, lon: place.lon, name: displayName }; syncLocationUI(displayName); load({ ai: state.personal, message: (I18N[state.lang] || I18N.en).updating }); },
  });
  bindCityCombobox(byId("dash-loc-search"), byId("dash-loc-suggestions"), {
    idPrefix: "dash-opt", getSelectedLabel: () => state.dashLoc?.name || "",
    onSelect: (place, displayName) => setDashLocation({ lat: place.lat, lon: place.lon, name: displayName, city_id: place.id || null }),
  });

  setupAutoRefresh();
  if ("serviceWorker" in navigator) {
    const reg = () => navigator.serviceWorker.register("/static/js/sw.js").catch(() => {});
    if (document.readyState === "complete") reg(); else window.addEventListener("load", reg);
  }
}
init();
