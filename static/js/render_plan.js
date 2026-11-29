/** Section renderers for verdicts, forecast timeline, indoor purifier sizer, commute CO2, trail, and sources. */
import { h, $$, byId, fill } from "./dom.js";
import { renderForecast, renderTable, renderLegend } from "./chart.js";
import { I18N, PROVIDERS, LANG_NAMES } from "./i18n.js";

const GLYPH = { go: "✓", limit: "!", avoid: "✕" };

/** Create plan section renderers bound to app state and formatting helpers. */
export function createPlanRenderer({ state, readProfile, fmtTime, cap, num }) {
  function renderAiNote() {
    const ai = state.ai || {};
    let t;
    if (ai.used) t = `Personalized wording by Gemini (${ai.model}) in ${LANG_NAMES[ai.lang] || "English"}. Every number comes from Saans's rule engine.`;
    else if (ai.reason === "skipped") t = state.user ? "Signed in: switch saved locations in the sidebar, or open Profile Dashboard to manage your details." : "General plan shown for guests. Sign in with Google or adjust Household below.";
    else if (ai.reason === "no_key") t = "Gemini isn't configured on this server, so the plan uses Saans's built-in rules.";
    else t = "Gemini didn't respond, so this plan uses Saans's built-in rules. Press Build my plan to retry.";
    byId("ai-note").textContent = t;
  }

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
      active?.classList.remove("active");
      active = bar;
      bar.classList.add("active");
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
      const volCuFt = v("sz-sqft") * v("sz-ceil");
      const cadrCfm = v("sz-cadr");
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

  function renderIndoor(plan) {
    fill(byId("tips"), plan.indoor.tips.map((t) => h("li", {}, h("b", { text: t.tip }), h("p", { class: "why", text: t.why }))));
    renderSizer(byId("sizer"), readProfile().home);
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
    if (air.bias_factor) {
      rows.push(h("li", {}, h("span", { class: "st", text: "Forecast" }),
        h("span", { text: `Model forecast scaled by ×${air.bias_factor} to match what live monitors read right now.` })));
    } else {
      rows.push(h("li", {}, h("span", { class: "st", text: "Forecast" }), h("span", { text: "Raw CAMS model output." })));
    }
    const w = air.weather;
    if (w) {
      rows.push(h("li", {}, h("span", { class: "st", text: "Weather" }),
        h("span", { text: `${num(w.temp_c)} °C, humidity ${num(w.humidity)}%, wind ${num(w.wind_kmh)} km/h.` })));
    }
    fill(byId("trail"), rows);
    byId("disclaimer").textContent = plan.disclaimer;
  }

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

  return { renderAiNote, renderVerdicts, renderForecastSection, renderDaily, renderIndoor, renderSustain, renderTrail, renderSources };
}
