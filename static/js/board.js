/** India Now 154-city AQI leaderboard view controller. */
import { h, byId, fill } from "./dom.js";
import { I18N } from "./i18n.js";

/** Create the India Now city leaderboard controller. */
export function createBoardController({ state, api, fmtTime, cap, syncLocationUI, load, autoRefreshMs }) {
  let boardRows = [];
  let boardAsc = false;
  let boardAt = 0;
  const boardPrev = {};

  function pickCity(id) {
    const t = I18N[state.lang] || I18N.en;
    const matched = (state.cfg?.cities || []).find((c) => c.id === id);
    state.userPickedLoc = true;
    state.loc = { city: id, name: matched?.name || cap(id) };
    syncLocationUI(state.loc.name);
    location.hash = "#air";
    load({ ai: state.personal, message: `${t.updating}` });
  }

  function renderBoard() {
    const q = (byId("board-search")?.value || "").toLowerCase().trim();
    const rows = [...boardRows]
      .filter((r) => !q || r.name.toLowerCase().includes(q) || r.state.toLowerCase().includes(q))
      .sort((a, b) => (boardAsc ? a.aqi - b.aqi : b.aqi - a.aqi));
    fill(byId("board"), rows.map((r, i) => {
      const prev = boardPrev[r.id];
      let trendEl = null;
      if (prev != null && prev !== r.aqi) {
        const up = r.aqi > prev;
        trendEl = h("span", {
          style: `color:${up ? "var(--lv4)" : "var(--lv0)"};font-weight:700;font-size:.8rem;margin-left:.2rem`,
          title: `Was ${prev}, now ${r.aqi}`,
          text: up ? "↑" : "↓",
        });
      }
      const nmSpan = h("span", { class: "nm" }, r.name, trendEl || "", h("small", { text: r.state }));
      const barWrap = h("span", { class: "bar-cell" }, h("div", { class: `bar lv-${r.level}` }));
      barWrap.firstChild.style.width = `${Math.max(r.aqi / 5, 2)}%`;
      return h("li", {}, h("button", {
        type: "button",
        onclick: () => pickCity(r.id),
        "aria-label": `${r.name}: AQI ${r.aqi}, ${r.category}. Open plan.`,
      },
      h("span", { class: "rank", text: i + 1 }),
      nmSpan,
      barWrap,
      h("span", { class: "av" }, String(r.aqi), h("small", { text: r.category }))));
    }));
  }

  async function loadBoard(force = true) {
    if (!force && Date.now() - boardAt < autoRefreshMs && boardRows.length) return;
    byId("board-error").hidden = true;
    const bRef = byId("board-refresh");
    if (bRef) {
      bRef.classList.add("is-refreshing");
      bRef.disabled = true;
    }
    try {
      const d = await api(force ? "/api/leaderboard?refresh=1" : "/api/leaderboard");
      boardRows.forEach((r) => { boardPrev[r.id] = r.aqi; });
      boardRows = d.cities;
      boardAt = Date.now();
      byId("board-meta").textContent = `${d.source}. Updated ${fmtTime(d.updated_at)}.`;
      const ledeEl = byId("india-lede");
      if (ledeEl) ledeEl.textContent = `Particle pollution across ${boardRows.length} cities, worst first. Pick a city to get its plan.`;
      renderBoard();
    } catch (e) {
      const box = byId("board-error");
      box.textContent = `The city ranking isn't available: ${e.message}`;
      box.hidden = false;
    } finally {
      if (bRef) {
        bRef.classList.remove("is-refreshing");
        bRef.disabled = false;
      }
    }
  }

  function initBoardHandlers() {
    byId("board-refresh")?.addEventListener("click", () => loadBoard(true));
    byId("board-search")?.addEventListener("input", renderBoard);
    byId("board-sort")?.addEventListener("click", () => {
      const t = I18N[state.lang] || I18N.en;
      boardAsc = !boardAsc;
      byId("board-sort").textContent = boardAsc ? t.showWorstFirst : t.showCleanestFirst;
      renderBoard();
    });
  }

  return {
    loadBoard,
    renderBoard,
    initBoardHandlers,
    isBoardAsc: () => boardAsc,
    shouldAutoRefreshBoard: (now) => !byId("view-india")?.hidden && boardAt && now - boardAt >= autoRefreshMs,
  };
}
