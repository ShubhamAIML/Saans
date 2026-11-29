/** Multi-rule automated email schedule manager UI controller. */
import { h, byId, fill } from "./dom.js";

/** Create the automated email timer rule manager controller. */
export function createEmailTimerController({ state, post, fmtTime, setStatusMsg, showToast, confirmDelete }) {
  function getEmailRulesList() {
    const acc = state.account || {};
    if (Array.isArray(acc.email_rules) && acc.email_rules.length) {
      return acc.email_rules.map((r) => ({ ...r }));
    }
    if (acc.email_auto_enabled) {
      return [{
        rule_id: "rule-default",
        label: "Automated air brief",
        enabled: true,
        condition: acc.email_condition || "aqi_above",
        schedule_time: acc.email_schedule_time || "07:30",
        interval_hours: Number(acc.email_interval_hours || 6),
        location_id: acc.email_location_id || "",
        alert_aqi: Number(acc.alert_aqi || 150),
        last_sent_at: acc.email_last_sent_at || "",
      }];
    }
    return [];
  }

  function populateTimerLocationSelect(selectedId = "") {
    const locEl = byId("timer-location");
    if (!locEl) return;
    const opts = [h("option", { value: "", text: "Home city / active profile" })];
    for (const sp of state.savedProfiles || []) {
      const cShort = (sp.location?.name || "").split(",")[0].trim();
      opts.push(h("option", { value: sp.profile_id, text: `${sp.label}${cShort ? " · " + cShort : ""}` }));
    }
    fill(locEl, opts);
    locEl.value = selectedId || "";
  }

  function syncMailTimerFields() {
    const cond = byId("timer-condition")?.value || "aqi_above";
    const aqiWrap = byId("timer-aqi-wrap");
    const timeWrap = byId("timer-time-wrap");
    const intWrap = byId("timer-interval-wrap");
    if (aqiWrap) aqiWrap.hidden = !(cond === "aqi_above" || cond === "both");
    if (timeWrap) timeWrap.hidden = !(cond === "daily_time" || cond === "both");
    if (intWrap) intWrap.hidden = cond !== "interval_hours";
  }

  function applyTimerFormValues(rule, acc) {
    if (byId("timer-enabled")) byId("timer-enabled").checked = rule ? Boolean(rule.enabled) : true;
    if (byId("timer-label")) byId("timer-label").value = rule?.label || "";
    if (byId("timer-condition")) byId("timer-condition").value = rule?.condition || "aqi_above";
    if (byId("timer-aqi")) byId("timer-aqi").value = String(rule?.alert_aqi ?? acc.alert_aqi ?? 150);
    if (byId("timer-time")) byId("timer-time").value = rule?.schedule_time || "07:30";
    if (byId("timer-interval")) byId("timer-interval").value = String(rule?.interval_hours || 6);
    populateTimerLocationSelect(rule?.location_id || "");
    if (byId("save-timer-btn")) byId("save-timer-btn").textContent = rule ? "Update email rule" : "Save email rule";
    syncMailTimerFields();
  }

  function startNewTimerRule() {
    state.timerEditId = null;
    applyTimerFormValues(null, state.account || {});
  }

  function editTimerRule(rl) {
    if (!rl) return;
    state.timerEditId = rl.rule_id;
    applyTimerFormValues(rl, state.account || {});
    setStatusMsg("timer-msg", `Editing '${rl.label || "email rule"}'.`, true);
    byId("mail-timer-panel")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function saveEmailRulesArray(nextRules, toastMsg = "Automated email rules updated.") {
    if (!state.user) return;
    const accPrev = state.account || {};
    const primary = nextRules.find((r) => r.enabled) || nextRules[0] || null;
    const payload = {
      ...accPrev,
      email_rules: nextRules,
      email_auto_enabled: nextRules.some((r) => Boolean(r.enabled)),
      email_condition: primary ? primary.condition : (accPrev.email_condition || "aqi_above"),
      email_schedule_time: primary ? primary.schedule_time : (accPrev.email_schedule_time || "07:30"),
      email_interval_hours: primary ? primary.interval_hours : (accPrev.email_interval_hours || 6),
      email_location_id: primary ? primary.location_id : (accPrev.email_location_id || ""),
    };
    const res = await post("/api/account", payload);
    state.account = res.account || payload;
    renderMailTimerForm();
    showToast(toastMsg, "on", 2500);
  }

  async function toggleTimerRule(ruleId) {
    const rules = getEmailRulesList();
    const idx = rules.findIndex((r) => r.rule_id === ruleId);
    if (idx < 0) return;
    rules[idx].enabled = !rules[idx].enabled;
    const verb = rules[idx].enabled ? "enabled" : "paused";
    try {
      await saveEmailRulesArray(rules, `Rule '${rules[idx].label || "Email alert"}' ${verb}.`);
    } catch (err) {
      showToast(err.message || "Could not update email rule.", "off", 3400);
    }
  }

  async function deleteTimerRule(ruleId, label) {
    const target = label || "this email rule";
    const ok = await confirmDelete(target, "email rule");
    if (!ok) return;
    const rules = getEmailRulesList().filter((r) => r.rule_id !== ruleId);
    if (state.timerEditId === ruleId) state.timerEditId = null;
    try {
      await saveEmailRulesArray(rules, `Deleted '${target}' rule.`);
      setStatusMsg("timer-msg", `Deleted '${target}' rule.`, true);
    } catch (err) {
      setStatusMsg("timer-msg", err.message || "Could not delete email rule.", false);
      showToast(err.message || "Could not delete email rule.", "off", 3400);
    }
  }

  function renderTimerRulesCards() {
    const rules = getEmailRulesList();
    const countEl = byId("timer-count");
    const cardsEl = byId("timer-cards");
    const activeCount = rules.filter((r) => r.enabled).length;
    if (countEl) countEl.textContent = rules.length ? `${rules.length} saved · ${activeCount} active` : "0 saved";
    if (!cardsEl) return;

    if (!rules.length) {
      fill(cardsEl, h("div", { class: "panel saved-card" },
        h("p", { class: "hint", text: "No automated email rules set yet. Configure a rule above and click Save email rule." })));
      return;
    }

    const condLabels = {
      aqi_above: (r) => `When AQI ≥ ${r.alert_aqi ?? 150}`,
      daily_time: (r) => `Daily at ${r.schedule_time || "07:30"} IST`,
      both: (r) => `Daily ${r.schedule_time || "07:30"} + AQI ≥ ${r.alert_aqi ?? 150}`,
      interval_hours: (r) => `Every ${r.interval_hours || 6} hour${Number(r.interval_hours) === 1 ? "" : "s"}`,
    };

    fill(cardsEl, rules.map((rl) => {
      const condDesc = (condLabels[rl.condition] || condLabels.aqi_above)(rl);
      const sp = (state.savedProfiles || []).find((p) => p.profile_id === rl.location_id);
      const locName = sp ? `${sp.label} (${(sp.location?.name || "").split(",")[0].trim() || "Saved"})` : (state.account?.home_city || "Home city / active profile");
      const lastStr = rl.last_sent_at ? fmtTime(rl.last_sent_at) : "Not sent yet";
      return h("article", { class: `saved-card${rl.enabled ? " is-active" : ""}` },
        h("div", { class: "saved-card-top" },
          h("div", {},
            h("h3", { class: "saved-card-title", text: rl.label || condDesc }),
            h("div", { class: "saved-card-loc", text: condDesc })),
          h("span", { class: `profile-sync-badge${rl.enabled ? "" : " is-paused"}`, text: rl.enabled ? "Active" : "Paused" })),
        h("div", { class: "saved-card-meta" },
          h("div", { text: `Monitor: ${locName}` }),
          (rl.condition === "aqi_above" || rl.condition === "both") ? h("div", { text: `Threshold: AQI ≥ ${rl.alert_aqi ?? 150}` }) : "",
          h("div", { text: `Last sent: ${lastStr}` })),
        h("div", { class: "saved-card-actions" },
          h("button", { type: "button", class: "btn-quiet", text: rl.enabled ? "Pause" : "Enable", onclick: () => toggleTimerRule(rl.rule_id) }),
          h("button", { type: "button", class: "btn-quiet", text: "Edit", onclick: () => editTimerRule(rl) }),
          h("button", { type: "button", class: "btn-quiet saved-del-btn", text: "Delete", onclick: () => deleteTimerRule(rl.rule_id, rl.label || condDesc) })));
    }));
  }

  function renderMailTimerForm() {
    const acc = state.account || {};
    const rules = getEmailRulesList();
    const editingRule = state.timerEditId ? rules.find((r) => r.rule_id === state.timerEditId) : null;
    if (!editingRule) state.timerEditId = null;
    applyTimerFormValues(editingRule, acc);

    const lastEl = byId("timer-last-sent");
    if (lastEl) lastEl.textContent = acc.email_last_sent_at ? `Last auto-sent: ${fmtTime(acc.email_last_sent_at)}` : "";

    const smtpNote = byId("timer-smtp-note");
    if (smtpNote) {
      const hasSmtp = Boolean(state.cfg?.services?.smtp);
      smtpNote.hidden = hasSmtp;
      if (!hasSmtp) smtpNote.textContent = "Note: Direct auto-email requires SMTP settings (SMTP_HOST, SMTP_USER, SMTP_PASS) in .env.";
    }
    renderTimerRulesCards();
  }

  function initEmailTimerHandlers() {
    byId("timer-new-btn")?.addEventListener("click", () => {
      startNewTimerRule();
      setStatusMsg("timer-msg", "Ready to add a new automated email rule.", true);
      byId("timer-label")?.focus();
    });
    byId("timer-condition")?.addEventListener("change", syncMailTimerFields);
    byId("mail-timer-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.user) return;
      const btn = byId("save-timer-btn");
      if (btn) btn.disabled = true;
      setStatusMsg("timer-msg", "Saving email rule…", true);
      try {
        const rules = getEmailRulesList();
        const cond = byId("timer-condition")?.value || "aqi_above";
        const labelInput = (byId("timer-label")?.value || "").trim();
        const aqiVal = Math.max(50, Math.min(500, Number(byId("timer-aqi")?.value || state.account?.alert_aqi || 150)));
        const condDefault = {
          aqi_above: `AQI ≥ ${aqiVal} alert`,
          daily_time: `Daily ${byId("timer-time")?.value || "07:30"} IST brief`,
          both: `Daily + AQI ≥ ${aqiVal}`,
          interval_hours: `Every ${byId("timer-interval")?.value || 6}h update`,
        }[cond] || "Automated air brief";

        const ruleObj = {
          rule_id: state.timerEditId || `rule_${Date.now().toString(36)}`,
          label: labelInput || condDefault,
          enabled: Boolean(byId("timer-enabled")?.checked),
          condition: cond,
          schedule_time: byId("timer-time")?.value || "07:30",
          interval_hours: Number(byId("timer-interval")?.value || 6),
          location_id: byId("timer-location")?.value || "",
          alert_aqi: aqiVal,
          last_sent_at: "",
        };

        const existingIdx = state.timerEditId ? rules.findIndex((r) => r.rule_id === state.timerEditId) : -1;
        if (existingIdx >= 0) {
          ruleObj.last_sent_at = rules[existingIdx].last_sent_at || "";
          rules[existingIdx] = ruleObj;
        } else {
          rules.push(ruleObj);
        }

        const wasEdit = existingIdx >= 0;
        state.timerEditId = null;
        await saveEmailRulesArray(rules, wasEdit ? "Email rule updated." : "New email rule saved.");
        setStatusMsg("timer-msg", wasEdit ? "Email rule updated." : "New automated email rule saved.", true);
      } catch (err) {
        setStatusMsg("timer-msg", err.message || "Could not save email rule.", false);
        showToast(err.message || "Could not save email rule.", "off", 3400);
      } finally {
        if (btn) btn.disabled = false;
      }
    });
  }

  return { renderMailTimerForm, initEmailTimerHandlers };
}
