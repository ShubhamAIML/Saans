import { h, s, $, $$, byId, fill } from "./dom.js";
import { LEVELS } from "./chart.js";
import { I18N, PERSONAS } from "./i18n.js";
import { bindCityCombobox } from "./search.js";
import { initShareHandlers } from "./share.js";
import { createParticleSystem } from "./particles.js";
import { createProfileManager } from "./profile_ui.js";
import { createAlertController } from "./alerts.js";
import { createChatController } from "./chat.js";
import { createBoardController } from "./board.js";
import { createLocationDetector } from "./location.js";
import { createHeroRenderer } from "./render_hero.js";
import { createPlanRenderer } from "./render_plan.js";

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
function setupScrollReveal() {
  const blocks = document.querySelectorAll("#results .block:not([hidden])");
  if (!blocks.length) return;
  blocks.forEach((b, idx) => {
    b.style.setProperty("--reveal-d", `${Math.min(idx, 6) * 55}ms`);
    b.classList.add("is-visible");
  });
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
  requestAnimationFrame(() => requestAnimationFrame(setupScrollReveal));
}

const { syncAlertsUI, showToast, checkAlert, bindAlertButton } = createAlertController(state);

const { renderHero, renderPersonalSuggestions } = createHeroRenderer({
  state,
  fmtDate,
  ago,
  plural,
  num,
  syncLocationUI,
  getParticleSystem: () => particleSystem,
  checkAlert,
});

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

const {
  renderAiNote,
  renderVerdicts,
  renderForecastSection,
  renderDaily,
  renderIndoor,
  renderSustain,
  renderTrail,
  renderSources,
} = createPlanRenderer({ state, readProfile, fmtTime, cap, num });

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
    const reg = () => navigator.serviceWorker.register("/static/js/sw.js").catch(() => { });
    if (document.readyState === "complete") reg(); else window.addEventListener("load", reg);
  }
}
init();
