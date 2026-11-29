/** In-app toasts, AQI alert banner, and Web Notification API alert handling. */
import { h, byId, fill } from "./dom.js";
import { I18N } from "./i18n.js";

const ALERTS_KEY = "saans_alerts_enabled";

/** Create the alerts and toast controller bound to shared client state. */
export function createAlertController(state) {
  let alertBannerTimer = null;
  let toastTimer = null;

  function isAlertsEnabled() {
    try { return localStorage.getItem(ALERTS_KEY) === "1"; } catch { return false; }
  }

  function setAlertsEnabled(on) {
    try { localStorage.setItem(ALERTS_KEY, on ? "1" : "0"); } catch { /* ignore */ }
    syncAlertsUI();
  }

  function syncAlertsUI() {
    const btn = byId("notify-btn");
    const txt = byId("notify-text");
    const t = I18N[state.lang] || I18N.en;
    const on = isAlertsEnabled();
    if (btn) {
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-pressed", String(on));
    }
    if (txt) {
      txt.textContent = on ? (t.alertsOnBtn || "Alerts on") : (t.alertsBtn || "Alerts");
    }
  }

  function showToast(text, variant = "info", durationMs = 3400) {
    const region = byId("toast-region");
    if (!region) {
      const sr = byId("toast");
      if (sr) sr.textContent = text;
      return;
    }
    if (toastTimer) { clearTimeout(toastTimer); toastTimer = null; }
    fill(region);
    const el = h("div", { class: `toast is-${variant}`, role: "status" },
      h("span", { class: "toast-dot", "aria-hidden": "true" }),
      h("span", { class: "toast-text", text }));
    region.appendChild(el);
    requestAnimationFrame(() => el.classList.add("is-visible"));
    if (durationMs > 0) {
      toastTimer = setTimeout(() => {
        el.classList.remove("is-visible");
        setTimeout(() => { if (el.parentNode) el.remove(); }, 240);
      }, durationMs);
    }
  }

  function showAlertBanner(text, variant = "warn", autoHideMs = 0) {
    const box = byId("alert-banner");
    if (!box) return;
    if (alertBannerTimer) { clearTimeout(alertBannerTimer); alertBannerTimer = null; }
    box.textContent = text;
    box.className = `alert-banner${variant === "severe" ? " is-severe" : variant === "info" ? " is-info" : ""}`;
    box.hidden = false;
    if (autoHideMs > 0) {
      alertBannerTimer = setTimeout(() => { box.hidden = true; }, autoHideMs);
    }
  }

  async function sendBrowserNotification(title, body) {
    if (!("Notification" in window) || Notification.permission !== "granted") return false;
    try {
      if ("serviceWorker" in navigator) {
        const reg = await navigator.serviceWorker.getRegistration();
        if (reg && reg.showNotification) {
          await reg.showNotification(title, { body, icon: "/static/favicon.svg" });
          return true;
        }
      }
      new Notification(title, { body, icon: "/static/favicon.svg" });
      return true;
    } catch {
      return false;
    }
  }

  function checkAlert(air, plan, force = false) {
    const box = byId("alert-banner");
    if (!isAlertsEnabled()) {
      if (box && !alertBannerTimer) box.hidden = true;
      return;
    }
    const aqi = air.current.naqi.value;
    const threshold = Number(state.account?.alert_aqi) || 150;
    if (aqi >= threshold) {
      showAlertBanner(`AQI Alert: ${air.location.name} is at AQI ${aqi} (${air.current.naqi.category}). ${plan.headline}`,
        aqi >= 300 ? "severe" : "warn");
    } else if (box && !alertBannerTimer) {
      box.hidden = true;
    }

    const lastAlertKey = "saans_last_alert";
    const lastAlert = parseInt(localStorage.getItem(lastAlertKey) || "0", 10);
    if (!force && Date.now() - lastAlert < 4 * 3600 * 1000) return;
    if (aqi >= threshold) {
      sendBrowserNotification(`Saans Alert: AQI ${aqi} in ${air.location.name}`,
        `${plan.headline} ${plan.summary.split(".")[0]}.`);
      try { localStorage.setItem(lastAlertKey, Date.now().toString()); } catch { /* ignore */ }
    }
  }

  function bindAlertButton() {
    const notifyBtn = byId("notify-btn");
    if (!notifyBtn) return;
    if ("Notification" in window && Notification.permission === "granted" && localStorage.getItem(ALERTS_KEY) === null) {
      try { localStorage.setItem(ALERTS_KEY, "1"); } catch { /* ignore */ }
    }
    syncAlertsUI();

    notifyBtn.addEventListener("click", async () => {
      const t = I18N[state.lang] || I18N.en;
      if (isAlertsEnabled()) {
        setAlertsEnabled(false);
        const box = byId("alert-banner");
        if (box) box.hidden = true;
        showToast(t.alertsOffToast || "Alerts turned off.", "off");
        return;
      }
      let pushGranted = false;
      if ("Notification" in window && window.isSecureContext) {
        try {
          const perm = Notification.permission === "granted" ? "granted" : await Notification.requestPermission();
          if (perm === "granted") {
            pushGranted = true;
            await sendBrowserNotification("Saans alerts enabled", "You'll be alerted whenever air quality reaches Poor (AQI 150+) or worse.");
          }
        } catch {
          pushGranted = false;
        }
      }
      setAlertsEnabled(true);
      showToast(
        pushGranted
          ? (t.alertsOnToast || "Alerts turned on: you'll be notified whenever AQI reaches 150+.")
          : (t.alertsOnInAppToast || "In-app alerts turned on for AQI 150+."),
        "on"
      );
      const th = Number(state.account?.alert_aqi) || 150;
      if (state.air && state.plan && state.air.current.naqi.value >= th) {
        checkAlert(state.air, state.plan, true);
      }
    });
  }

  return { syncAlertsUI, showToast, showAlertBanner, checkAlert, bindAlertButton };
}
