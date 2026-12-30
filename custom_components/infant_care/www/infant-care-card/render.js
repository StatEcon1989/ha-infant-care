import {
  EVENT_TYPES,
  escapeHtml,
  eventSummary,
  medicationPresets,
} from "./model.js";

export const EVENT_ICONS = {
  diaper: "emoticon-poop",
  temperature: "thermometer",
  weight: "weight",
  height: "ruler",
  medication: "pill",
  breastfeeding: "mother-nurse",
  bottle: "baby-bottle-outline",
  solids: "food-apple",
  sleep: "sleep",
};

export function icon(name) {
  return `<ha-icon icon="mdi:${name}" aria-hidden="true"></ha-icon>`;
}

function options(items, selected) {
  return items.map((item) => `
    <option value="${escapeHtml(item.value)}" ${item.value === selected ? "selected" : ""}>
      ${escapeHtml(item.label)}
    </option>`).join("");
}

function field(label, control) {
  const requiredMarker = control.includes(" required")
    ? '<span class="required-marker" aria-hidden="true">*</span>'
    : "";
  return `<label><span>${escapeHtml(label)}${requiredMarker}</span>${control}</label>`;
}

function input(fieldName, value, attributes = "") {
  return `<input data-scope="fields" data-field="${fieldName}" value="${escapeHtml(value)}" ${attributes}>`;
}

function selectField(fieldName, items, selected, action = "") {
  return `<select data-scope="fields" data-field="${fieldName}" ${action} required>
    ${options(items, selected)}
  </select>`;
}

function renderFields(form, tr, events) {
  const fields = form.fields;
  switch (form.type) {
    case "diaper":
      return field(tr.labels.state, selectField("state", [
        { value: "wet", label: tr.diaperStates.wet },
        { value: "dirty", label: tr.diaperStates.dirty },
        { value: "both", label: tr.diaperStates.both },
      ], fields.state));
    case "temperature":
      return field(tr.labels.value, input("value", fields.value, 'type="number" step="0.1" required')) + field(tr.labels.site, selectField("site", [
        { value: "axillary", label: tr.sites.axillary },
        { value: "forehead", label: tr.sites.forehead },
        { value: "rectal", label: tr.sites.rectal },
        { value: "ear", label: tr.sites.ear },
      ], fields.site));
    case "weight":
      return field(tr.labels.value, input("value", fields.value, 'type="number" min="0" step="0.01" required'));
    case "height":
      return field(tr.labels.value, input("value", fields.value, 'type="number" min="0" step="0.1" required'));
    case "medication": {
      const presets = medicationPresets(events);
      const presetField = presets.length ? field(tr.labels.medicationPreset, `
        <select data-action="medication-preset">
          <option value="">${escapeHtml(tr.labels.customMedication)}</option>
          ${presets.map((preset, index) => `
            <option value="${index}" ${preset.name === fields.name && preset.dosage === fields.dosage ? "selected" : ""}>
              ${escapeHtml(`${preset.name} · ${preset.dosage}`)}
            </option>`).join("")}
        </select>`) : "";
      return presetField + field(tr.labels.name, input("name", fields.name, 'required')) + field(tr.labels.dosage, input("dosage", fields.dosage, 'required'));
    }
    case "breastfeeding":
      return field(tr.labels.side, selectField("side", [
        { value: "left", label: tr.sides.left },
        { value: "right", label: tr.sides.right },
        { value: "both", label: tr.sides.both },
      ], fields.side)) + field(tr.labels.duration, input("duration_minutes", fields.duration_minutes, 'type="number" min="1" step="1" required'));
    case "bottle":
      return field(tr.labels.amount, input("amount", fields.amount, 'type="number" min="0" step="1" required'));
    case "solids":
      return field(tr.labels.food, input("food", fields.food, 'required'));
    case "sleep":
      return field(tr.labels.sleepStart, input("start", fields.start, 'type="datetime-local" required')) + field(tr.labels.sleepEnd, input("end", fields.end, 'type="datetime-local"'));
    default:
      return "";
  }
}

export function renderForm(form, tr, events) {
  const title = form.mode === "edit" ? tr.labels.editEntry : tr.labels.newEntry;
  const submitLabel = form.mode === "edit" ? tr.labels.save : tr.labels.add;
  return `
    <dialog class="event-dialog" aria-labelledby="event-form-title" tabindex="-1" autofocus>
      <form class="event-form" data-action="save-event">
        <h3 id="event-form-title">${escapeHtml(title)}</h3>
        ${field(tr.labels.eventType, `
          <select data-action="form-type" required>
            ${options(EVENT_TYPES.map((type) => ({ value: type, label: tr.eventTypes[type] })), form.type)}
          </select>`)}
        ${field(tr.labels.timestamp, `<input data-field="timestamp" type="datetime-local" value="${escapeHtml(form.timestamp)}" required>`)}
        ${field(tr.labels.caregiver, `<input data-field="caregiver" value="${escapeHtml(form.caregiver)}">`)}
        ${renderFields(form, tr, events)}
        <details class="comment-field" ${form.comment ? "open" : ""}>
          <summary>${icon("comment-text-outline")}${escapeHtml(tr.labels.comment)}</summary>
          <textarea data-field="comment">${escapeHtml(form.comment)}</textarea>
        </details>
        <div class="form-actions">
          <button type="submit" class="primary">${icon(form.mode === "edit" ? "content-save" : "plus")}${escapeHtml(submitLabel)}</button>
          <button type="button" data-action="cancel-edit">${icon("close")}${escapeHtml(tr.labels.cancel)}</button>
        </div>
      </form>
    </dialog>`;
}

export function renderTimeline(events, tr, formatDateTime) {
  if (!events.length) {
    return `<p>${escapeHtml(tr.labels.noEvents)}</p>`;
  }
  return `<ul class="timeline">${events.map((event) => `
    <li>
      ${icon(EVENT_ICONS[event.type] ?? "clipboard-text-outline")}
      <div class="event-body">
        <strong>${escapeHtml(tr.eventTypes[event.type] ?? event.type)}</strong>
        <span>${escapeHtml(eventSummary(event, tr, formatDateTime))}</span>
        <time datetime="${escapeHtml(event.timestamp)}">${escapeHtml(formatDateTime(event.timestamp))}</time>
        <small>${escapeHtml(tr.labels.caregiver)}: ${escapeHtml(event.caregiver)}</small>
        ${event.comment ? `<small>${escapeHtml(event.comment)}</small>` : ""}
      </div>
      <div class="event-actions">
        <button type="button" data-action="edit" data-event-id="${escapeHtml(event.id)}">
          ${icon("pencil")}${escapeHtml(tr.labels.edit)}
        </button>
        <button type="button" data-action="delete" data-event-id="${escapeHtml(event.id)}" danger>
          ${icon("delete")}${escapeHtml(tr.labels.delete)}
        </button>
      </div>
    </li>`).join("")}</ul>`;
}
