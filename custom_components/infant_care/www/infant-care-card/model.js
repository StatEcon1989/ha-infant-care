export const EVENT_TYPES = [
  "diaper",
  "temperature",
  "weight",
  "height",
  "medication",
  "breastfeeding",
  "bottle",
  "solids",
  "sleep",
];

export const FEEDING_TYPES = ["breastfeeding", "bottle", "solids"];
export const QUICK_LOG_TYPES = ["breastfeeding", "bottle"];

export const QUICK_FILTER_TYPES = {
  diaper: ["diaper"],
  feeding: FEEDING_TYPES,
  medication: ["medication"],
  temperature: ["temperature"],
};

export function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  })[character]);
}

export function toDatetimeLocal(value) {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 16);
}

export function fromDatetimeLocal(value) {
  return value ? new Date(value).toISOString() : null;
}

export function compareEventsDescending(left, right) {
  return Date.parse(right.timestamp) - Date.parse(left.timestamp);
}

export function latestEvent(events, types) {
  const accepted = Array.isArray(types) ? types : [types];
  return [...events]
    .filter((event) => accepted.includes(event.type))
    .sort(compareEventsDescending)[0] ?? null;
}

export function filterEvents(events, filters = {}) {
  const quickTypes = filters.quickFilter
    ? QUICK_FILTER_TYPES[filters.quickFilter]
    : null;
  const accepted = quickTypes ?? (filters.eventType ? [filters.eventType] : null);
  const start = filters.start ? Date.parse(filters.start) : null;
  const end = filters.end ? Date.parse(filters.end) : null;

  return events
    .filter((event) => !filters.childId || event.child_id === filters.childId)
    .filter((event) => !accepted || accepted.includes(event.type))
    .filter((event) => start === null || Date.parse(event.timestamp) >= start)
    .filter((event) => end === null || Date.parse(event.timestamp) <= end)
    .sort(compareEventsDescending);
}

export function quickLogFields(events, eventType) {
  if (!QUICK_LOG_TYPES.includes(eventType)) {
    return null;
  }
  const previous = latestEvent(events, eventType);
  return previous ? { ...previous.fields } : null;
}

export function medicationPresets(events) {
  const presets = [];
  const seen = new Set();
  for (const event of [...events].sort(compareEventsDescending)) {
    if (event.type !== "medication") {
      continue;
    }
    const key = JSON.stringify([event.fields.name, event.fields.dosage]);
    if (!seen.has(key)) {
      seen.add(key);
      presets.push({ name: event.fields.name, dosage: event.fields.dosage });
    }
  }
  return presets;
}

function defaultFields(eventType, events, now) {
  const previous = latestEvent(events, eventType);
  if (previous && ["diaper", "breastfeeding", "bottle", "medication"].includes(eventType)) {
    return { ...previous.fields };
  }
  const defaults = {
    diaper: { state: "wet" },
    temperature: { value: "", site: "axillary" },
    weight: { value: "" },
    height: { value: "" },
    medication: { name: "", dosage: "" },
    breastfeeding: { side: "left", duration_minutes: "" },
    bottle: { amount: "" },
    solids: { food: "" },
    sleep: { start: toDatetimeLocal(now), end: "" },
  };
  return { ...defaults[eventType] };
}

export function createFormState({
  event = null,
  eventType = "diaper",
  childId = "",
  caregiver = "",
  events = [],
  now = new Date(),
} = {}) {
  if (event) {
    const fields = { ...event.fields };
    if (event.type === "sleep") {
      fields.start = toDatetimeLocal(fields.start);
      fields.end = fields.end ? toDatetimeLocal(fields.end) : "";
    }
    return {
      mode: "edit",
      eventId: event.id,
      childId: event.child_id,
      type: event.type,
      timestamp: toDatetimeLocal(event.timestamp),
      caregiver: event.caregiver,
      comment: event.comment ?? "",
      fields,
    };
  }
  return {
    mode: "create",
    eventId: null,
    childId,
    type: eventType,
    timestamp: toDatetimeLocal(now),
    caregiver,
    comment: "",
    fields: defaultFields(eventType, events, now),
  };
}

export function serializeFormFields(eventType, fields) {
  const serialized = { ...fields };
  for (const key of ["value", "amount", "duration_minutes"]) {
    if (key in serialized) {
      serialized[key] = Number(serialized[key]);
    }
  }
  if (eventType === "sleep") {
    serialized.start = fromDatetimeLocal(serialized.start);
    serialized.end = serialized.end ? fromDatetimeLocal(serialized.end) : null;
  }
  return serialized;
}

export function eventSummary(event, tr, formatDateTime) {
  const fields = event.fields;
  switch (event.type) {
    case "diaper":
      return tr.diaperStates[fields.state] ?? fields.state;
    case "temperature":
      return `${fields.value} ${tr.units.celsius} · ${tr.sites[fields.site] ?? fields.site}`;
    case "weight":
      return `${fields.value} ${tr.units.kg}`;
    case "height":
      return `${fields.value} ${tr.units.cm}`;
    case "medication":
      return `${fields.name} · ${fields.dosage}`;
    case "breastfeeding":
      return `${tr.sides[fields.side] ?? fields.side} · ${fields.duration_minutes} ${tr.units.minutes}`;
    case "bottle":
      return `${fields.amount} ${tr.units.ml}`;
    case "solids":
      return fields.food;
    case "sleep": {
      const end = fields.end ? formatDateTime(fields.end) : tr.labels.ongoing;
      const duration = event.duration_minutes === null || event.duration_minutes === undefined
        ? ""
        : ` · ${event.duration_minutes} ${tr.units.minutes}`;
      return `${formatDateTime(fields.start)} – ${end}${duration}`;
    }
    default:
      return event.type;
  }
}
