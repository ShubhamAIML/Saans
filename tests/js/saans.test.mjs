import test from "node:test";
import assert from "node:assert/strict";

import { TOP_10_CITIES, PERSONAS, I18N, PROVIDERS, LANG_NAMES } from "../../static/js/i18n.js";
import { LEVELS, hourLabel } from "../../static/js/chart.js";

test("TOP_10_CITIES and PERSONAS define valid Indian presets", () => {
  assert.equal(TOP_10_CITIES.length, 10);
  for (const city of TOP_10_CITIES) {
    assert.ok(city.id && city.name && city.state);
    assert.ok(city.lat >= 6 && city.lat <= 38);
    assert.ok(city.lon >= 68 && city.lon <= 98);
  }
  assert.ok(PERSONAS.length >= 4);
  for (const persona of PERSONAS) {
    assert.ok(persona.label && persona.city && persona.p);
  }
});

test("I18N English and Hindi dictionaries stay aligned on key labels", () => {
  assert.deepEqual(Object.keys(LANG_NAMES).sort(), ["en", "hi"]);
  const requiredKeys = [
    "navAir", "navIndia", "navProfile", "navAbout",
    "useLocation", "buildPlan", "whatIsSafe", "next36", "indoorAir", "askSaans",
    "skyLabels", "verdictLabels", "status",
  ];
  for (const key of requiredKeys) {
    assert.ok(I18N.en[key], `Missing English key: ${key}`);
    assert.ok(I18N.hi[key], `Missing Hindi key: ${key}`);
  }
  assert.deepEqual(Object.keys(I18N.en.skyLabels).sort(), Object.keys(I18N.hi.skyLabels).sort());
  assert.deepEqual(Object.keys(I18N.en.status).sort(), Object.keys(I18N.hi.status).sort());
});

test("PROVIDERS and LEVELS define all 6 NAQI bands and chart hourLabel formats IST time", () => {
  assert.equal(LEVELS.length, 6);
  assert.equal(LEVELS[0], "Good");
  assert.equal(LEVELS[5], "Severe");
  assert.ok(PROVIDERS.openaq && PROVIDERS.cpcb && PROVIDERS["open-meteo"]);
  const lbl = hourLabel("2026-11-24T10:30:00+05:30");
  assert.match(lbl, /10\s*am/i);
});
