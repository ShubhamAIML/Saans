/** Browser GPS and server IP-geolocation detection inside India. */
import { byId } from "./dom.js";
import { I18N } from "./i18n.js";

/** Create GPS + IP location detector bound to client state and loaders. */
export function createLocationDetector({ state, api, syncLocationUI, setLocationUpdating, showError, hideError, load }) {
  function applyDetectedCoords(coords, detectedName, isAuto = false) {
    if (isAuto && state.userPickedLoc) {
      setLocationUpdating(false);
      return;
    }
    const t = I18N[state.lang] || I18N.en;
    state.geoCoords = coords;
    state.loc = detectedName ? { ...coords, name: detectedName } : coords;
    const inp = byId("city-search");
    if (inp) inp.value = detectedName || "";
    syncLocationUI(detectedName || "");
    load({ ai: state.personal, refresh: true, message: t.updating });
  }

  async function tryIpFallback(isAuto) {
    const reqSeq = state.seq;
    try {
      const ipLoc = await api("/api/ip-location");
      applyDetectedCoords({ lat: ipLoc.lat, lon: ipLoc.lon }, ipLoc.name, isAuto);
    } catch {
      if (reqSeq === state.seq && byId("results")?.getAttribute("aria-busy") !== "true") {
        setLocationUpdating(false);
      }
      if (isAuto) {
        if (!state.userPickedLoc && !state.loc) {
          state.loc = { lat: 28.6139, lon: 77.2090, name: "Delhi" };
          syncLocationUI("Delhi");
          load({ ai: false, refresh: true, message: "Could not detect location automatically — loading Delhi…" });
        }
      } else {
        showError("Couldn't get your location",
          !window.isSecureContext
            ? "Browser GPS requires HTTPS or localhost, and automatic IP location couldn't resolve. Search or pick your city above."
            : "Location access was blocked or timed out. Search or pick your city instead.");
      }
    }
  }

  function detectLocation(isAuto = false) {
    const t = I18N[state.lang] || I18N.en;
    if (isAuto && state.userPickedLoc) return;
    if (!isAuto) {
      state.userPickedLoc = true;
      hideError();
    } else {
      const vEl = byId("verdict");
      const sEl = byId("summary");
      if (vEl && !state.air) vEl.textContent = "Requesting your location…";
      if (sEl && !state.air) sEl.textContent = "Please allow location permission (or search any Indian city above) to load air quality and your household plan.";
    }
    setLocationUpdating(true, t.locating, { mode: "locating" });
    if (!navigator.geolocation || !window.isSecureContext) {
      tryIpFallback(isAuto);
      return;
    }
    navigator.geolocation.getCurrentPosition((pos) => {
      applyDetectedCoords({ lat: +pos.coords.latitude.toFixed(3), lon: +pos.coords.longitude.toFixed(3) }, "", isAuto);
    }, () => {
      tryIpFallback(isAuto);
    }, { enableHighAccuracy: false, timeout: 8000, maximumAge: 0 });
  }

  return { detectLocation };
}
