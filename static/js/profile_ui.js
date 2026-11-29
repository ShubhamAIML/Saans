/** Signed-in profile switcher, Google Sheets saved places dashboard, and email rule manager. */
import { h, $$, byId, fill } from "./dom.js";
import { I18N } from "./i18n.js";
import { createEmailTimerController } from "./email_timer_ui.js";

const EMPTY_AVATAR_URI = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'/%3E";

const PROFILE_TAG_LABELS = {
  early_morning: "5–8 am routine",
  morning: "8–11 am routine",
  afternoon: "12–4 pm routine",
  evening: "5–8 pm routine",
  night: "8–11 pm routine",
  walking: "Walking",
  running: "Running",
  cycling: "Cycling",
  yoga_outdoor: "Yoga",
  sports: "Sports",
  n95_ffp2: "N95/FFP2",
  kn95_kf94: "KN95",
  surgical: "Surgical mask",
  asthma: "Asthma",
  allergic_sinus: "Sinus/Allergy",
  copd_bronchitis: "COPD",
  heart_bp: "Heart/BP",
  migraine_smoke: "Smoke trigger",
  eye_throat_irritation: "Eye/Throat",
};

/** Create the profile, saved-locations, and automated email timer controller. */
export function createProfileManager({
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
  getSelectedLabel,
}) {
  function setSheetMsg(text, ok = true) {
    const el = byId("sheet-msg");
    const panel = byId("auth-profiles-panel");
    const savedBox = byId("saved-profiles-box");
    if (state.user) {
      const hasMsg = Boolean(text && text.trim());
      if (panel) panel.hidden = !hasMsg;
      if (savedBox) savedBox.hidden = !hasMsg;
    } else if (savedBox) {
      savedBox.hidden = false;
    }
    if (!el) return;
    el.textContent = text;
    el.className = `fine sheet-msg ${text ? (ok ? "is-ok" : "is-err") : ""}`;
  }

  function setStatusMsg(id, text, ok = true) {
    const el = byId(id);
    if (!el) return;
    el.textContent = text;
    el.className = `fine sheet-msg ${text ? (ok ? "is-ok" : "is-err") : ""}`;
  }

  function renderSidebarPersonalSummary() {
    const box = byId("sidebar-personal-summary");
    const tagsEl = byId("sidebar-personal-tags");
    const titleEl = byId("sidebar-personal-title");
    if (!box || !tagsEl) return;
    if (!state.user) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    const acc = state.account || {};
    const name = acc.display_name || state.user.name || "";
    if (titleEl) titleEl.textContent = name ? `${name}'s profile` : "Your profile";

    const chips = [];
    if (acc.routine_window && PROFILE_TAG_LABELS[acc.routine_window]) chips.push(PROFILE_TAG_LABELS[acc.routine_window]);
    if (acc.outdoor_activity && PROFILE_TAG_LABELS[acc.outdoor_activity]) chips.push(PROFILE_TAG_LABELS[acc.outdoor_activity]);
    for (const s of (acc.sensitivities || []).slice(0, 3)) {
      if (PROFILE_TAG_LABELS[s]) chips.push(PROFILE_TAG_LABELS[s]);
    }
    if (acc.mask_preference && PROFILE_TAG_LABELS[acc.mask_preference]) chips.push(PROFILE_TAG_LABELS[acc.mask_preference]);
    chips.push(`Alert ≥ AQI ${acc.alert_aqi || 150}`);
    fill(tagsEl, chips.map((txt) => h("span", { class: "personal-tag", text: txt })));
  }

  function renderSavedProfiles() {
    const guestBox = byId("guest-sync-hint");
    const authPanel = byId("auth-profiles-panel");
    const chipsEl = byId("saved-profile-chips");
    const examplesWrap = byId("examples-wrap");
    const hintEl = byId("household-hint");
    const buildBtn = byId("build");
    const t = I18N[state.lang] || I18N.en;

    if (examplesWrap) examplesWrap.hidden = Boolean(state.user);
    if (hintEl) {
      hintEl.textContent = state.user
        ? (state.lang === "hi"
          ? "यहाँ बदलाव केवल आज की योजना का प्रीव्यू दिखाते हैं — प्रोफ़ाइल बदलने के लिए Profile डैशबोर्ड खोलें।"
          : "Switch saved profiles above, or tweak below to preview today's plan (your saved Google Sheet profiles stay unchanged).")
        : t.householdHint;
    }
    if (buildBtn && buildBtn.disabled === false) {
      buildBtn.textContent = state.user
        ? (state.lang === "hi" ? "प्रीव्यू योजना बनाएँ" : "Preview plan")
        : t.buildPlan;
    }
    renderSidebarPersonalSummary();

    const heroSw = byId("hero-profile-switcher");
    const heroChips = byId("hero-profile-chips");
    if (heroSw && heroChips) {
      if (!state.user) {
        heroSw.hidden = true;
      } else {
        heroSw.hidden = false;
        if (!state.savedProfiles.length) {
          fill(heroChips, h("a", {
            href: "#profile",
            class: "hero-prof-chip",
            text: "+ Add your first saved location",
          }));
        } else {
          fill(heroChips, state.savedProfiles.map((sp) => {
            const cityShort = (sp.location?.name || "").split(",")[0].trim() || "Saved";
            const isAct = sp.profile_id === state.activeProfileId;
            return h("button", {
              type: "button",
              class: `hero-prof-chip${isAct ? " is-active" : ""}`,
              text: `${sp.label} · ${cityShort}`,
              onclick: () => activateSavedProfile(sp),
            });
          }));
        }
      }
    }

    if (!guestBox || !authPanel) return;

    const savedBox = byId("saved-profiles-box");
    if (!state.user) {
      if (savedBox) savedBox.hidden = false;
      guestBox.hidden = false;
      authPanel.hidden = true;
      return;
    }
    guestBox.hidden = true;
    const hasMsg = Boolean(byId("sheet-msg")?.textContent?.trim());
    authPanel.hidden = !hasMsg;
    if (savedBox) savedBox.hidden = !hasMsg;

    if (chipsEl) {
      if (!state.savedProfiles.length) {
        fill(chipsEl, h("span", { class: "fine", text: "No saved profiles yet. Add places in Profile Dashboard." }));
      } else {
        fill(chipsEl, state.savedProfiles.map((sp) => {
          const cityShort = (sp.location?.name || "").split(",")[0].trim() || "Saved place";
          const isAct = sp.profile_id === state.activeProfileId;
          return h("button", {
            type: "button",
            class: `saved-chip${isAct ? " is-active" : ""}`,
            text: `${sp.label} · ${cityShort}`,
            onclick: () => activateSavedProfile(sp),
          });
        }));
      }
    }
  }

  function chooseInitialSavedProfile() {
    if (!state.savedProfiles.length) return null;
    try {
      const rememberedId = localStorage.getItem("saans_active_profile_id");
      if (rememberedId) {
        const remembered = state.savedProfiles.find((sp) => sp.profile_id === rememberedId);
        if (remembered) return remembered;
      }
    } catch { /* ignore */ }
    const homeCity = (state.account?.home_city || "").trim().toLowerCase();
    if (homeCity) {
      const byHome = state.savedProfiles.find((sp) =>
        (sp.location?.name || "").toLowerCase().includes(homeCity) ||
        (sp.label || "").trim().toLowerCase() === homeCity
      );
      if (byHome) return byHome;
    }
    return state.savedProfiles[0];
  }

  function activateSavedProfile(sp) {
    if (!sp) return;
    const t = I18N[state.lang] || I18N.en;
    state.activeProfileId = sp.profile_id;
    try { localStorage.setItem("saans_active_profile_id", sp.profile_id); } catch { /* ignore */ }
    state.userPickedLoc = true;
    state.personal = true;
    const locName = sp.location?.name || sp.label;
    state.loc = { lat: sp.location.lat, lon: sp.location.lon, name: locName };
    state.autoMatchedLocKey = `${sp.location.city_id || locName}|${Math.round(sp.location.lat * 100)}|${Math.round(sp.location.lon * 100)}`;
    writeProfileFromServer(sp.profile);
    syncLocationUI(locName);
    renderSavedProfiles();
    load({ ai: true, refresh: true, message: `${t.updating} (${sp.label})` });
  }

  function maybeApplyProfileForLocation(loc, air, forceApply = false) {
    if (!state.user) return;
    const locKey = `${air?.location?.city_id || loc?.name || ""}|${Math.round((loc?.lat || 0) * 100)}|${Math.round((loc?.lon || 0) * 100)}`;
    if (!forceApply && locKey === state.autoMatchedLocKey) return;
    state.autoMatchedLocKey = locKey;
    const match = findMatchingProfile(loc, air);
    if (match) {
      state.activeProfileId = match.profile_id;
      writeProfileFromServer(match.profile);
      renderSavedProfiles();
      if (!state.personal || forceApply) {
        state.personal = true;
        load({ ai: true, refresh: false, message: `Applying your '${match.label}' profile…` });
      }
    } else {
      state.activeProfileId = null;
      renderSavedProfiles();
      if (forceApply) {
        load({ ai: true, refresh: false, message: "Loading your personalized plan…" });
      }
    }
  }

  function setDashLocation(loc) {
    state.dashLoc = loc ? { ...loc } : null;
    const inp = byId("dash-loc-search");
    const badge = byId("dash-loc-selected");
    if (inp && loc?.name && document.activeElement !== inp) inp.value = loc.name;
    if (badge) {
      badge.textContent = loc?.name
        ? `Selected: ${loc.name}${loc.lat != null ? ` (${Number(loc.lat).toFixed(2)}, ${Number(loc.lon).toFixed(2)})` : ""}`
        : "No location selected yet — search a city or click 'Use current'.";
    }
  }

  function readDashProfile() {
    const n = (id, d) => { const el = byId(id); if (!el) return d; const v = el.value.trim(); return v === "" ? d : Number(v); };
    const val = (id) => (byId(id)?.value || "").trim();
    return {
      members: $$('input[name="dash-members"]:checked').map((i) => i.value),
      commute: { mode: byId("dash-commute-mode")?.value || "car", km: n("dash-commute-km", 0), days: n("dash-commute-days", 0) },
      home: { room_sqft: n("dash-home-sqft", 160), ceiling_ft: n("dash-home-ceil", 9), purifier_cadr_cfm: n("dash-home-cadr", 0) },
      environment: {
        place_type: val("dash-env-place"),
        road_proximity: val("dash-env-road"),
        floor_level: val("dash-env-floor"),
        ventilation_type: val("dash-env-vent"),
        location_notes: val("dash-env-notes"),
      },
      lang: state.lang,
    };
  }

  function writeDashProfile(p) {
    const setVal = (id, v) => { const el = byId(id); if (el) el.value = v; };
    const members = p?.members || [];
    $$('input[name="dash-members"]').forEach((i) => { i.checked = members.includes(i.value); });
    setVal("dash-commute-mode", p?.commute?.mode || p?.mode || "car");
    setVal("dash-commute-km", p?.commute?.km ?? p?.km ?? 10);
    setVal("dash-commute-days", p?.commute?.days ?? p?.days ?? 5);
    setVal("dash-home-sqft", p?.home?.room_sqft ?? p?.sqft ?? 160);
    setVal("dash-home-ceil", p?.home?.ceiling_ft ?? p?.ceil ?? 9);
    setVal("dash-home-cadr", p?.home?.purifier_cadr_cfm ?? p?.cadr ?? 0);
    const env = p?.environment || {};
    setVal("dash-env-place", env.place_type || "");
    setVal("dash-env-road", env.road_proximity || "");
    setVal("dash-env-floor", env.floor_level || "");
    setVal("dash-env-vent", env.ventilation_type || "");
    setVal("dash-env-notes", env.location_notes || "");
    syncCommute("dash-commute-mode", "dash-commute-km", "dash-commute-days");
  }

  function startNewDashboardProfile() {
    state.dashEditId = null;
    const titleEl = byId("dash-form-title");
    const lblEl = byId("dash-label");
    const delBtn = byId("dash-del-btn");
    const errEl = byId("dash-form-error");
    if (titleEl) titleEl.textContent = "Add location profile";
    if (delBtn) delBtn.hidden = true;
    if (errEl) { errEl.hidden = true; errEl.textContent = ""; }
    const fallbackLoc = state.loc ? { ...state.loc } : { city: "delhi", name: "Delhi", lat: 28.6139, lon: 77.2090 };
    setDashLocation(fallbackLoc);
    if (lblEl) lblEl.value = "";
    writeDashProfile(readProfile());
  }

  function editDashboardProfile(sp) {
    if (!sp) return;
    state.dashEditId = sp.profile_id;
    const titleEl = byId("dash-form-title");
    const lblEl = byId("dash-label");
    const delBtn = byId("dash-del-btn");
    const errEl = byId("dash-form-error");
    if (titleEl) titleEl.textContent = `Edit '${sp.label}' profile`;
    if (lblEl) lblEl.value = sp.label || "";
    if (delBtn) delBtn.hidden = false;
    if (errEl) { errEl.hidden = true; errEl.textContent = ""; }
    setDashLocation(sp.location);
    writeDashProfile(sp.profile);
    setStatusMsg("dash-msg", "", true);
    byId("dash-profile-panel")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderAccountForm() {
    const acc = state.account || {};
    const setVal = (id, v) => { const el = byId(id); if (el) el.value = v; };
    setVal("acc-display-name", acc.display_name || state.user?.name || "");
    setVal("acc-phone", acc.phone || "");
    setVal("acc-home-city", acc.home_city || "");
    setVal("acc-alert-aqi", acc.alert_aqi ?? 150);
    setVal("acc-health-notes", acc.health_notes || "");
    setVal("acc-age-group", acc.age_group || "");
    setVal("acc-occupation", acc.occupation || "");
    setVal("acc-routine-window", acc.routine_window || "");
    setVal("acc-outdoor-activity", acc.outdoor_activity || "");
    setVal("acc-mask-preference", acc.mask_preference || "");
    const sens = acc.sensitivities || [];
    $$('input[name="acc-sensitivities"]').forEach((inp) => { inp.checked = sens.includes(inp.value); });
  }

  function confirmDelete(label, kind = "location") {
    const modal = byId("confirm-modal");
    const titleEl = byId("confirm-title");
    const bodyEl = byId("confirm-body");
    const cancelBtn = byId("confirm-cancel");
    const okBtn = byId("confirm-ok");
    const isRule = kind === "email rule";
    const safeLabel = label || (isRule ? "this email rule" : "this location");
    if (!modal || !okBtn || !cancelBtn) {
      return Promise.resolve(window.confirm(`Delete '${safeLabel}' ${isRule ? "email rule" : "location profile"}?`));
    }
    const prevFocus = document.activeElement;
    if (titleEl) titleEl.textContent = isRule ? `Delete '${safeLabel}' rule?` : `Delete '${safeLabel}' location?`;
    if (bodyEl) {
      bodyEl.textContent = isRule
        ? `Are you sure you want to delete "${safeLabel}" from your automated email rules? This action cannot be undone.`
        : `Are you sure you want to delete "${safeLabel}" from your saved locations? This action cannot be undone.`;
    }
    modal.hidden = false;
    okBtn.focus();

    return new Promise((resolve) => {
      const cleanup = (ans) => {
        modal.hidden = true;
        okBtn.removeEventListener("click", onOk);
        cancelBtn.removeEventListener("click", onCancel);
        modal.removeEventListener("click", onBackdrop);
        document.removeEventListener("keydown", onEsc);
        if (prevFocus && typeof prevFocus.focus === "function" && document.contains(prevFocus)) {
          prevFocus.focus();
        }
        resolve(ans);
      };
      const onOk = () => cleanup(true);
      const onCancel = () => cleanup(false);
      const onBackdrop = (e) => { if (e.target === modal) cleanup(false); };
      const onEsc = (e) => { if (e.key === "Escape") cleanup(false); };
      okBtn.addEventListener("click", onOk);
      cancelBtn.addEventListener("click", onCancel);
      modal.addEventListener("click", onBackdrop);
      document.addEventListener("keydown", onEsc);
    });
  }

  const { renderMailTimerForm, initEmailTimerHandlers } = createEmailTimerController({
    state,
    post,
    fmtTime,
    setStatusMsg,
    showToast,
    confirmDelete,
  });

  async function deleteProfileById(profileId, label) {
    if (!profileId || !state.user) return;
    const sp = state.savedProfiles.find((p) => p.profile_id === profileId);
    const targetLabel = label || sp?.label || "this location";
    if (!await confirmDelete(targetLabel)) return;

    try {
      const res = await del(`/api/profiles/${encodeURIComponent(profileId)}`);
      state.savedProfiles = res.profiles || [];
      if (state.activeProfileId === profileId) state.activeProfileId = null;
      if (state.dashEditId === profileId) startNewDashboardProfile();
      renderSavedProfiles();
      renderProfileDashboard();
      setSheetMsg("Saved location deleted.", true);
      setStatusMsg("dash-msg", `Deleted '${targetLabel}'.`, true);
      showToast(`Deleted '${targetLabel}' location.`, "info", 2400);
    } catch (err) {
      setSheetMsg(err.message || "Could not delete profile.", false);
      setStatusMsg("dash-msg", err.message || "Could not delete profile.", false);
      showToast(err.message || "Could not delete profile.", "off", 3500);
    }
  }

  function renderProfileDashboard() {
    const guestCard = byId("profile-guest-card");
    const authContent = byId("profile-auth-content");
    if (!guestCard || !authContent) return;

    if (!state.user) {
      guestCard.hidden = false;
      authContent.hidden = true;
      const pgWrap = byId("profile-google-signin");
      const pgFallback = byId("profile-signin-fallback");
      const hasGis = Boolean(state.cfg?.google?.auth_enabled && window.google?.accounts?.id && pgWrap?.childElementCount);
      if (pgWrap) pgWrap.hidden = !hasGis;
      if (pgFallback) pgFallback.hidden = hasGis;
      return;
    }

    guestCard.hidden = true;
    authContent.hidden = false;
    const displayName = state.account?.display_name || state.user.name || state.user.email;
    const profName = byId("prof-name");
    const profEmail = byId("prof-email");
    const profAvatar = byId("prof-avatar");
    if (profName) profName.textContent = displayName;
    if (profEmail) profEmail.textContent = state.user.email || "";
    if (profAvatar) {
      if (state.user.picture) {
        profAvatar.src = state.user.picture;
        profAvatar.alt = `${displayName} profile photo`;
        profAvatar.hidden = false;
      } else {
        profAvatar.src = EMPTY_AVATAR_URI;
        profAvatar.hidden = true;
      }
    }

    renderAccountForm();
    renderMailTimerForm();

    const countEl = byId("prof-count");
    const cardsEl = byId("prof-cards");
    if (countEl) countEl.textContent = `${state.savedProfiles.length} saved`;
    if (cardsEl) {
      if (!state.savedProfiles.length) {
        fill(cardsEl, h("div", { class: "panel saved-card" },
          h("p", { class: "hint", text: "No location profiles saved yet. Use the 'Add location profile' form above to create Home, Office, or Parents' profiles." })));
      } else {
        fill(cardsEl, state.savedProfiles.map((sp) => {
          const isAct = sp.profile_id === state.activeProfileId;
          const members = (sp.profile?.members || []).length ? sp.profile.members.join(", ") : "Standard household";
          const cm = sp.profile?.commute || {};
          const hm = sp.profile?.home || {};
          const env = sp.profile?.environment || {};
          const envParts = [env.place_type, env.road_proximity, env.ventilation_type].filter(Boolean).map((x) => x.replace(/_/g, " "));
          const commuteStr = cm.mode === "wfh" ? "Works from home" : `${cm.mode || "car"} · ${cm.km ?? 0} km × ${cm.days ?? 0} d/wk`;
          const homeStr = `${hm.room_sqft ?? 160} sq ft · CADR ${hm.purifier_cadr_cfm ?? 0} CFM`;
          return h("article", { class: `saved-card${isAct ? " is-active" : ""}` },
            h("div", { class: "saved-card-top" },
              h("div", {},
                h("h3", { class: "saved-card-title", text: sp.label }),
                h("div", { class: "saved-card-loc", text: sp.location?.name || "Saved location" })
              ),
              isAct ? h("span", { class: "profile-sync-badge", text: "Active" }) : ""
            ),
            h("div", { class: "saved-card-meta" },
              h("div", { text: `Care: ${members}` }),
              h("div", { text: `Commute: ${commuteStr}` }),
              h("div", { text: `Room: ${homeStr}` }),
              envParts.length ? h("div", { text: `Env: ${envParts.join(" · ")}` }) : ""
            ),
            h("div", { class: "saved-card-actions" },
              h("button", { type: "button", class: "btn-quiet", text: "Use on My air", onclick: () => { activateSavedProfile(sp); location.hash = "#air"; } }),
              h("button", { type: "button", class: "btn-quiet", text: "Edit", onclick: () => editDashboardProfile(sp) }),
              h("button", { type: "button", class: "btn-quiet saved-del-btn", text: "Delete", onclick: () => deleteProfileById(sp.profile_id, sp.label) })
            )
          );
        }));
      }
    }
  }

  function renderAuthUI() {
    const gWrap = byId("google-signin-btn");
    const fallback = byId("auth-signin-fallback");
    const badge = byId("user-badge");
    const avatar = byId("user-avatar");
    const nameEl = byId("user-name");
    const oneClickWrap = byId("one-click-email-wrap");
    const oneClickBtn = byId("one-click-email-btn");
    if (state.user) {
      if (gWrap) gWrap.hidden = true;
      if (fallback) fallback.hidden = true;
      if (badge) badge.hidden = false;
      const displayName = state.account?.display_name || state.user.name || state.user.email;
      if (nameEl) nameEl.textContent = displayName;
      if (avatar) {
        if (state.user.picture) {
          avatar.src = state.user.picture;
          avatar.alt = `${displayName} profile photo`;
          avatar.hidden = false;
        } else {
          avatar.src = EMPTY_AVATAR_URI;
          avatar.hidden = true;
        }
      }
      if (oneClickWrap) oneClickWrap.hidden = !state.user.email;
      if (oneClickBtn && state.user.email) {
        oneClickBtn.textContent = "Email me";
        oneClickBtn.title = `Send detailed report to ${state.user.email}`;
      }
    } else {
      if (badge) badge.hidden = true;
      if (oneClickWrap) oneClickWrap.hidden = true;
      const hasGis = Boolean(state.cfg?.google?.auth_enabled && window.google?.accounts?.id && gWrap?.childElementCount);
      if (gWrap) gWrap.hidden = !hasGis;
      if (fallback) fallback.hidden = hasGis;
    }
    renderSavedProfiles();
    renderProfileDashboard();
  }

  async function saveDashboardProfileToSheet(openOnAir = false) {
    if (!state.user) return;
    const err = validateForm("dash-profile-form");
    const box = byId("dash-form-error");
    if (box) { box.hidden = !err; box.textContent = err; }
    if (err) return;
    const targetLoc = state.dashLoc || state.loc;
    if (!targetLoc) {
      setStatusMsg("dash-msg", "Please pick a location for this profile first.", false);
      return;
    }
    const label = (byId("dash-label")?.value || "").trim() || (targetLoc.name || "Home").split(",")[0].trim();
    const btn = byId("dash-save-btn");
    if (btn) btn.disabled = true;
    setStatusMsg("dash-msg", "Saving to Google Sheet…", true);
    try {
      const res = await post("/api/profiles", {
        profile_id: state.dashEditId || null,
        label,
        location: targetLoc,
        profile: readDashProfile(),
      });
      state.savedProfiles = res.profiles || [];
      const saved = res.saved;
      state.dashEditId = saved?.profile_id || null;
      if (saved) editDashboardProfile(saved);
      renderSavedProfiles();
      renderProfileDashboard();
      setStatusMsg("dash-msg", `Saved '${saved.label}' to Google Sheet.`, true);
      showToast(`Saved '${saved.label}' profile to Google Sheet.`, "on", 2600);
      if (openOnAir && saved) {
        activateSavedProfile(saved);
        location.hash = "#air";
      }
    } catch (e) {
      setStatusMsg("dash-msg", e.message || "Could not save profile.", false);
      showToast(e.message || "Could not save profile to Google Sheet.", "off", 3600);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function initDashboardHandlers() {
    byId("account-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.user) return;
      const btn = byId("save-account-btn");
      if (btn) btn.disabled = true;
      setStatusMsg("account-msg", "Saving detailed profile…", true);
      try {
        const accPrev = state.account || {};
        const payload = {
          ...accPrev,
          display_name: byId("acc-display-name")?.value || "",
          phone: byId("acc-phone")?.value || "",
          home_city: byId("acc-home-city")?.value || "",
          alert_aqi: Number(byId("acc-alert-aqi")?.value || 150),
          health_notes: byId("acc-health-notes")?.value || "",
          age_group: byId("acc-age-group")?.value || "",
          occupation: byId("acc-occupation")?.value || "",
          routine_window: byId("acc-routine-window")?.value || "",
          outdoor_activity: byId("acc-outdoor-activity")?.value || "",
          mask_preference: byId("acc-mask-preference")?.value || "",
          sensitivities: $$('input[name="acc-sensitivities"]:checked').map((i) => i.value),
        };
        const res = await post("/api/account", payload);
        state.account = res.account || payload;
        renderAuthUI();
        setStatusMsg("account-msg", "Detailed profile saved.", true);
        showToast("Detailed profile saved & personalized suggestions updated.", "on", 2600);
        if (state.loc) load({ ai: true, refresh: false, message: "Updating personalized suggestions…" });
      } catch (err) {
        setStatusMsg("account-msg", err.message || "Could not save detailed profile.", false);
        showToast(err.message || "Could not save detailed profile.", "off", 3400);
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    initEmailTimerHandlers();

    byId("prof-new-btn")?.addEventListener("click", () => {
      startNewDashboardProfile();
      setStatusMsg("dash-msg", "Ready to add a new location profile.", true);
      byId("dash-label")?.focus();
    });

    byId("dash-use-current-loc")?.addEventListener("click", () => {
      if (!state.loc) {
        showToast("Detect or select a location on My air first.", "off", 2600);
        return;
      }
      setDashLocation({
        name: state.air?.location?.name || state.loc.name || getSelectedLabel() || "Current location",
        lat: state.air?.location?.lat ?? state.loc.lat,
        lon: state.air?.location?.lon ?? state.loc.lon,
        city_id: state.air?.location?.city_id || state.loc.city || null,
      });
    });

    byId("dash-commute-mode")?.addEventListener("change", () => syncCommute("dash-commute-mode", "dash-commute-km", "dash-commute-days"));
    byId("dash-profile-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      saveDashboardProfileToSheet(false);
    });
    byId("dash-apply-btn")?.addEventListener("click", () => saveDashboardProfileToSheet(true));
    byId("dash-del-btn")?.addEventListener("click", async () => {
      if (!state.dashEditId) return;
      const delBtn = byId("dash-del-btn");
      if (delBtn) delBtn.disabled = true;
      try {
        await deleteProfileById(state.dashEditId);
      } finally {
        if (delBtn) delBtn.disabled = false;
      }
    });
  }

  return {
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
  };
}
