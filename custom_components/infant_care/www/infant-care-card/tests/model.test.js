import test from "node:test";
import assert from "node:assert/strict";

import de from "../translations/de.js";
import {
  createFormState,
  escapeHtml,
  eventSummary,
  filterEvents,
  fromDatetimeLocal,
  quickLogFields,
  medicationPresets,
  serializeFormFields,
  toDatetimeLocal,
} from "../model.js";

function event(id, type, timestamp, fields, childId = "child-1") {
  return {
    id,
    child_id: childId,
    type,
    timestamp,
    caregiver: "Alex",
    comment: null,
    fields,
    duration_minutes: null,
  };
}

const events = [
  event("diaper", "diaper", "2025-01-02T10:00:00Z", { state: "wet" }),
  event("bottle", "bottle", "2025-01-02T11:00:00Z", { amount: 120 }),
  event("solids", "solids", "2025-01-02T12:00:00Z", { food: "Pear" }),
  event("medication", "medication", "2025-01-02T13:00:00Z", { name: "Medicine", dosage: "1 ml" }),
];

test("filterEvents sorts, filters types, children, and inclusive time ranges", () => {
  assert.deepEqual(
    filterEvents(events, { quickFilter: "feeding" }).map((item) => item.id),
    ["solids", "bottle"],
  );
  assert.deepEqual(
    filterEvents(events, {
      eventType: "diaper",
      start: "2025-01-02T10:00:00Z",
      end: "2025-01-02T10:00:00Z",
    }).map((item) => item.id),
    ["diaper"],
  );
  assert.deepEqual(
    filterEvents(events, { childId: "child-2" }),
    [],
  );
  assert.equal(events[0].id, "diaper");
});

test("quickLogFields reuses feeding values and never bypasses the diaper form", () => {
  const diaper = event(
    "diaper-dirty",
    "diaper",
    "2025-01-02T09:30:00Z",
    { state: "dirty" },
  );
  assert.equal(quickLogFields([], "diaper"), null);
  assert.equal(quickLogFields([diaper], "diaper"), null);
  assert.equal(quickLogFields([], "breastfeeding"), null);
  assert.equal(quickLogFields([], "bottle"), null);
  assert.equal(
    createFormState({ eventType: "diaper", events: [diaper] }).fields.state,
    "dirty",
  );

  const breastfeeding = event(
    "feeding",
    "breastfeeding",
    "2025-01-02T09:00:00Z",
    { side: "right", duration_minutes: 20 },
  );
  const fields = quickLogFields([breastfeeding], "breastfeeding");
  assert.deepEqual(fields, { side: "right", duration_minutes: 20 });
  assert.notEqual(fields, breastfeeding.fields);
});

test("medicationPresets are unique and newest first", () => {
  const presets = medicationPresets([
    events[3],
    event("old", "medication", "2025-01-01T13:00:00Z", { name: "Medicine", dosage: "1 ml" }),
    event("other", "medication", "2025-01-01T12:00:00Z", { name: "Other", dosage: "2 ml" }),
  ]);
  assert.deepEqual(presets, [
    { name: "Medicine", dosage: "1 ml" },
    { name: "Other", dosage: "2 ml" },
  ]);
});

test("form states avoid assumed measurements and support sleep editing", () => {
  const create = createFormState({ eventType: "temperature", now: new Date("2025-01-02T10:00:00Z") });
  assert.equal(create.fields.value, "");
  assert.equal(create.fields.site, "axillary");

  const sleep = event("sleep", "sleep", "2025-01-02T10:00:00Z", {
    start: "2025-01-02T08:00:00Z",
    end: "2025-01-02T09:30:00Z",
  });
  sleep.duration_minutes = 90;
  const edit = createFormState({ event: sleep });
  assert.equal(edit.mode, "edit");
  assert.equal(edit.eventId, "sleep");
  assert.equal(edit.fields.start, toDatetimeLocal(sleep.fields.start));
  assert.deepEqual(serializeFormFields("sleep", edit.fields), {
    start: "2025-01-02T08:00:00.000Z",
    end: "2025-01-02T09:30:00.000Z",
  });
  assert.deepEqual(serializeFormFields("bottle", { amount: "125.5" }), { amount: 125.5 });
});

test("German event summaries and ongoing sleep need no logic strings", () => {
  const format = (value) => `formatted:${value}`;
  assert.equal(eventSummary(events[0], de, format), "Pipi");
  assert.equal(eventSummary(events[1], de, format), "120 ml");
  const sleep = event("sleep", "sleep", "2025-01-02T10:00:00Z", {
    start: "2025-01-02T08:00:00Z",
    end: null,
  });
  assert.equal(
    eventSummary(sleep, de, format),
    "formatted:2025-01-02T08:00:00Z – läuft",
  );
});

test("HTML escaping and datetime conversion preserve safety and instants", () => {
  const escaped = escapeHtml('<img src=x onerror="alert(1)">');
  assert.equal(escaped.includes("<img"), false);
  assert.match(escaped, /&lt;img/);

  const instant = new Date("2025-01-02T10:00:00.000Z");
  assert.equal(fromDatetimeLocal(toDatetimeLocal(instant)), instant.toISOString());
});
