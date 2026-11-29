/** Accessible live Indian city / town / area autocomplete combobox. */
import { h, $$, fill } from "./dom.js";
import { TOP_10_CITIES } from "./i18n.js";

/** Attach typeahead city search with keyboard navigation and ARIA state to an input + listbox pair. */
export function bindCityCombobox(searchInput, sugList, { idPrefix, getSelectedLabel, onSelect }) {
  if (!searchInput || !sugList) return;
  let activeIdx = -1;
  let currentItems = [];
  let debounceTimer = null;
  let searchAbort = null;

  const closeSuggestions = () => {
    sugList.hidden = true;
    searchInput.setAttribute("aria-expanded", "false");
    searchInput.setAttribute("aria-activedescendant", "");
    activeIdx = -1;
  };

  const setHighlight = (idx) => {
    activeIdx = idx;
    const opts = $$("li[role='option']", sugList);
    opts.forEach((li, i) => {
      const isSel = i === activeIdx;
      li.classList.toggle("active", isSel);
      li.setAttribute("aria-selected", String(isSel));
    });
    if (activeIdx >= 0 && opts[activeIdx]) {
      searchInput.setAttribute("aria-activedescendant", opts[activeIdx].id);
      opts[activeIdx].scrollIntoView({ block: "nearest" });
    } else {
      searchInput.setAttribute("aria-activedescendant", "");
    }
  };

  const showStatus = (text, isError = false) => {
    currentItems = [];
    activeIdx = -1;
    fill(sugList, h("li", {
      role: "status",
      class: `s-status${isError ? " s-error" : ""}`,
      text,
    }));
    sugList.hidden = false;
    searchInput.setAttribute("aria-expanded", "true");
    searchInput.setAttribute("aria-activedescendant", "");
  };

  const selectPlace = (place) => {
    const displayName = place.state ? `${place.name}, ${place.state}` : place.name;
    if (debounceTimer) clearTimeout(debounceTimer);
    if (searchAbort) searchAbort.abort();
    searchInput.value = displayName;
    closeSuggestions();
    onSelect(place, displayName);
  };

  const showTop10 = () => {
    if (debounceTimer) clearTimeout(debounceTimer);
    if (searchAbort) searchAbort.abort();
    currentItems = TOP_10_CITIES;
    fill(sugList, [
      h("li", { class: "s-head", role: "presentation", text: "Top 10 cities in India" }),
      ...TOP_10_CITIES.map((place, idx) => h("li", {
        id: `${idPrefix}-${idx}`,
        role: "option",
        "aria-selected": "false",
        onmousedown: (ev) => { ev.preventDefault(); selectPlace(place); },
      },
      h("strong", { class: "s-name", text: place.name }),
      h("span", { class: "s-state", text: `, ${place.state}` }))),
    ]);
    sugList.hidden = false;
    searchInput.setAttribute("aria-expanded", "true");
    setHighlight(-1);
  };

  const runSearch = async (query) => {
    if (searchAbort) searchAbort.abort();
    searchAbort = new AbortController();
    showStatus("Searching...");
    try {
      const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`, { signal: searchAbort.signal });
      let data = null;
      try { data = await res.json(); } catch { /* non-JSON */ }
      if (!res.ok) {
        throw new Error(data?.message || "Search failed. Please try again.");
      }
      const results = Array.isArray(data) ? data : [];
      if (searchInput.value.trim() !== query) return;
      if (!results.length) {
        showStatus(`No places found for '${query}'`);
        return;
      }
      currentItems = results;
      fill(sugList, results.map((place, idx) => h("li", {
        id: `${idPrefix}-${idx}`,
        role: "option",
        "aria-selected": "false",
        onmousedown: (ev) => { ev.preventDefault(); selectPlace(place); },
      },
      h("strong", { class: "s-name", text: place.name }),
      place.state ? h("span", { class: "s-state", text: `, ${place.state}` }) : "")));
      sugList.hidden = false;
      searchInput.setAttribute("aria-expanded", "true");
      setHighlight(-1);
    } catch (err) {
      if (err && err.name === "AbortError") return;
      showStatus(err?.message || "Search failed. Check your connection and try again.", true);
    }
  };

  searchInput.addEventListener("input", () => {
    if (debounceTimer) clearTimeout(debounceTimer);
    if (searchAbort) searchAbort.abort();
    const q = searchInput.value.trim();
    if (q.length < 2) {
      showTop10();
      return;
    }
    showStatus("Searching...");
    debounceTimer = setTimeout(() => runSearch(q), 300);
  });

  const openOnInteract = () => {
    const q = searchInput.value.trim();
    const sel = getSelectedLabel ? getSelectedLabel() : "";
    if (!q || q === sel) {
      searchInput.select?.();
      showTop10();
    } else if (currentItems.length) {
      sugList.hidden = false;
      searchInput.setAttribute("aria-expanded", "true");
    } else if (q.length >= 2) {
      runSearch(q);
    }
  };

  searchInput.addEventListener("focus", openOnInteract);
  searchInput.addEventListener("click", () => { if (sugList.hidden) openOnInteract(); });
  searchInput.addEventListener("blur", () => setTimeout(closeSuggestions, 140));
  searchInput.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { closeSuggestions(); return; }
    if (e.key === "ArrowDown" && currentItems.length) {
      e.preventDefault();
      setHighlight(activeIdx < currentItems.length - 1 ? activeIdx + 1 : 0);
      return;
    }
    if (e.key === "ArrowUp" && currentItems.length) {
      e.preventDefault();
      setHighlight(activeIdx > 0 ? activeIdx - 1 : currentItems.length - 1);
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      if (activeIdx >= 0 && currentItems[activeIdx]) {
        selectPlace(currentItems[activeIdx]);
      } else if (currentItems.length) {
        selectPlace(currentItems[0]);
      } else {
        const q = searchInput.value.trim();
        if (q.length >= 2) {
          if (debounceTimer) clearTimeout(debounceTimer);
          runSearch(q);
        }
      }
    }
  });
}
