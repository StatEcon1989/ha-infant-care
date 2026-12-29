import test from "node:test";
import assert from "node:assert/strict";

import de from "../translations/de.js";
import { createFormState } from "../model.js";
import { renderForm, renderTimeline } from "../render.js";

const format = (value) => `formatted:${value}`;

test("form renders steppers, medication history, and collapsed comments", () => {
  const bottle = createFormState({ eventType: "bottle" });
  const bottleHtml = renderForm(bottle, de, []);
  assert.match(bottleHtml, /type="number"/);
  assert.match(bottleHtml, /Menge in ml/);
  assert.doesNotMatch(bottleHtml, /<details class="comment-field" open/);

  const events = [{
    id: "medication",
    child_id: "child-1",
    type: "medication",
    timestamp: "2025-01-02T10:00:00Z",
    caregiver: "Alex",
    comment: null,
    fields: { name: "Medicine", dosage: "1 ml" },
  }];
  const medication = createFormState({ eventType: "medication", events });
  const medicationHtml = renderForm(medication, de, events);
  assert.match(medicationHtml, /Frühere Medikamente/);
  assert.match(medicationHtml, /Medicine · 1 ml/);
  assert.match(medicationHtml, /Eintrag hinzufügen/);
  assert.match(medicationHtml, /mdi:plus/);
});

test("diaper form is modal and offers Pipi and Kacka", () => {
  const diaper = createFormState({ eventType: "diaper" });
  const html = renderForm(diaper, de, []);

  assert.match(html, /<dialog class="event-dialog" aria-labelledby="event-form-title">/);
  assert.match(html, /<\/dialog>/);
  assert.match(html, /Pipi/);
  assert.match(html, /Kacka/);
  assert.match(html, /Pipi und Kacka/);
  assert.doesNotMatch(html, /nass|verschmutzt/);
});

test("timeline renders labeled actions and escapes user content", () => {
  const html = renderTimeline([{
    id: "event-1",
    child_id: "child-1",
    type: "diaper",
    timestamp: "2025-01-02T10:00:00Z",
    caregiver: "Alex",
    comment: '<img src=x onerror="alert(1)">',
    fields: { state: "wet" },
  }], de, format);

  assert.match(html, /Bearbeiten/);
  assert.match(html, /Löschen/);
  assert.match(html, /mdi:pencil/);
  assert.match(html, /mdi:delete/);
  assert.doesNotMatch(html, /<img src=x/);
  assert.match(html, /&lt;img src=x/);
  assert.match(html, /Pipi/);
});
