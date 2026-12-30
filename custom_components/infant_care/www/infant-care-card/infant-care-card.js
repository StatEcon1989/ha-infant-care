import de from "./translations/de.js";
import styles from "./styles.js";
import {
  EVENT_TYPES,
  QUICK_LOG_TYPES,
  createFormState,
  escapeHtml,
  eventSummary,
  filterEvents,
  fromDatetimeLocal,
  medicationPresets,
  quickLogFields,
  serializeFormFields,
} from "./model.js";
import {
  EVENT_ICONS,
  icon,
  renderForm,
  renderTimeline,
} from "./render.js";

const translationLoaders = {
  de: async () => de,
};

class InfantCareCard extends HTMLElement {
  constructor() {
    super();
    this._config = {};
    this._children = [];
    this._events = [];
    this._filters = { eventType: "", start: "", end: "", quickFilter: "" };
    this._form = null;
    this._selectedChildId = null;
    this._tr = de;
    this._busy = false;
    this._loadGeneration = 0;
    this._error = "";
    this._success = "";
  }

  connectedCallback() {
    if (this._listenersAttached) {
      return;
    }
    this._listenersAttached = true;
    this.addEventListener("click", (event) => this._handleClick(event));
    this.addEventListener("change", (event) => this._handleChange(event));
    this.addEventListener("input", (event) => this._handleInput(event));
    this.addEventListener("submit", (event) => this._handleSubmit(event));
  }

  disconnectedCallback() {
    clearTimeout(this._reloadTimer);
  }

  setConfig(config) {
    this._config = config;
  }

  set hass(hass) {
    const firstConnection = !this._hass;
    this._hass = hass;
    if (firstConnection) {
      this._initialize();
    } else if (!this._form) {
      clearTimeout(this._reloadTimer);
      this._reloadTimer = setTimeout(() => this._loadData(), 500);
    }
  }

  getCardSize() {
    return 10;
  }

  async _initialize() {
    this._renderLoading();
    await this._loadData();
  }

  async _loadData() {
    const generation = ++this._loadGeneration;
    this._busy = true;
    try {
      const config = await this._hass.callWS({ type: "infant_care/config/get" });
      if (generation !== this._loadGeneration) {
        return;
      }
      const loadTranslation = translationLoaders[config.language];
      if (!loadTranslation) {
        throw new Error("unsupported_language");
      }
      const translation = await loadTranslation();
      if (generation !== this._loadGeneration) {
        return;
      }
      this._tr = translation;
      this._children = config.children;
      const selectedExists = this._children.some(
        (child) => child.id === this._selectedChildId,
      );
      if (!selectedExists) {
        const configuredExists = this._children.some(
          (child) => child.id === this._config.child_id,
        );
        this._selectedChildId = configuredExists
          ? this._config.child_id
          : this._children[0]?.id ?? null;
      }
      const childId = this._selectedChildId;
      const events = childId
        ? await this._hass.callWS({
            type: "infant_care/events/list",
            child_id: childId,
          })
        : [];
      if (
        generation !== this._loadGeneration ||
        childId !== this._selectedChildId
      ) {
        return;
      }
      this._events = events;
      this._error = "";
    } catch (error) {
      if (generation !== this._loadGeneration) {
        return;
      }
      console.error("Infant Care card request failed", error);
      this._events = [];
      this._error = error.message === "unsupported_language"
        ? this._tr.errors.unsupportedLanguage
        : this._tr.errors.requestFailed;
    } finally {
      if (generation === this._loadGeneration) {
        this._busy = false;
        this._render();
      }
    }
  }

  _renderLoading() {
    this.innerHTML = `<style>${styles}</style><div class="card"><p>${escapeHtml(de.labels.loading)}</p></div>`;
  }

  _render() {
    const tr = this._tr;
    const visibleEvents = filterEvents(this._events, this._filters);
    const childSelector = this._children.length > 1 ? `
      <label>
        <span>${escapeHtml(tr.labels.child)}</span>
        <select data-action="child-select">
          ${this._children.map((child) => `
            <option value="${escapeHtml(child.id)}" ${child.id === this._selectedChildId ? "selected" : ""}>
              ${escapeHtml(child.name)}
            </option>`).join("")}
        </select>
      </label>` : "";
    const content = this._children.length ? `
      ${childSelector}
      <h3>${escapeHtml(tr.labels.quickLog)}</h3>
      <div class="quick-grid">
        ${EVENT_TYPES.map((type) => {
          const action = QUICK_LOG_TYPES.includes(type)
            ? "quick-log"
            : "open-create";
          return `<button type="button" data-action="${action}" data-event-type="${type}" ${this._selectedChildId ? "" : "disabled"}>
            ${icon(EVENT_ICONS[type])}${escapeHtml(tr.quickActions[type])}
          </button>`;
        }).join("")}
      </div>
      ${this._renderFilters(visibleEvents)}
      <h3>${escapeHtml(tr.labels.timeline)}</h3>
      ${renderTimeline(visibleEvents, tr, (value) => this._formatDateTime(value))}
    ` : `<p>${escapeHtml(tr.labels.noChildren)}</p>`;

    this.innerHTML = `
      <style>${styles}</style>
      <div class="card">
        <div class="header">
          <h2>${escapeHtml(tr.labels.title)}</h2>
          <button type="button" data-action="refresh" ${this._busy ? "disabled" : ""}>
            ${icon("refresh")}${escapeHtml(tr.labels.refresh)}
          </button>
        </div>
        ${this._busy ? `<p>${escapeHtml(tr.labels.loading)}</p>` : ""}
        ${this._error ? `<div class="error" role="alert">${escapeHtml(this._error)}</div>` : ""}
        ${this._success ? `<div class="success" role="status">${escapeHtml(this._success)}</div>` : ""}
        ${content}
      </div>
      ${this._form ? renderForm(this._form, tr, this._events) : ""}`;
    const dialog = this.querySelector(".event-dialog");
    if (dialog) {
      dialog.addEventListener("close", () => {
        if (this._form) {
          this._form = null;
          this._render();
        }
      }, { once: true });
      dialog.showModal();
      dialog.focus();
    }
  }

  _renderFilters(visibleEvents) {
    const tr = this._tr;
    const filters = this._filters;
    const hasFilters = filters.eventType || filters.start || filters.end || filters.quickFilter;
    let quickAnswer = "";
    if (filters.quickFilter) {
      const latest = visibleEvents[0];
      quickAnswer = `
        <section class="quick-answer">
          <h3>${escapeHtml(tr.quickFilters[filters.quickFilter])}</h3>
          <p>${latest ? escapeHtml(`${this._formatDateTime(latest.timestamp)} · ${eventSummary(latest, tr, (value) => this._formatDateTime(value))}`) : escapeHtml(tr.labels.noQuickAnswer)}</p>
        </section>`;
    }
    return `
      <h3>${escapeHtml(tr.labels.filters)}</h3>
      <div class="filters">
        <label>
          <span>${escapeHtml(tr.labels.eventType)}</span>
          <select data-action="filter-type">
            <option value="">${escapeHtml(tr.labels.allTypes)}</option>
            ${EVENT_TYPES.map((type) => `
              <option value="${type}" ${filters.eventType === type ? "selected" : ""}>
                ${escapeHtml(tr.eventTypes[type])}
              </option>`).join("")}
          </select>
        </label>
        <label>
          <span>${escapeHtml(tr.labels.start)}</span>
          <input type="datetime-local" data-filter="start" value="${escapeHtml(filters.start)}">
        </label>
        <label>
          <span>${escapeHtml(tr.labels.end)}</span>
          <input type="datetime-local" data-filter="end" value="${escapeHtml(filters.end)}">
        </label>
      </div>
      <div class="chips">
        ${Object.entries(tr.quickFilters).map(([key, label]) => `
          <button type="button" class="chip" data-action="quick-filter" data-quick-filter="${key}" aria-pressed="${filters.quickFilter === key}">
            ${icon("magnify")}${escapeHtml(label)}
          </button>`).join("")}
        ${hasFilters ? `<button type="button" data-action="clear-filters">${icon("filter-off")}${escapeHtml(tr.labels.clearFilters)}</button>` : ""}
      </div>
      ${quickAnswer}`;
  }

  _formatDateTime(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
      return String(value);
    }
    return new Intl.DateTimeFormat(this._tr.locale, {
      dateStyle: "short",
      timeStyle: "short",
    }).format(date);
  }

  _handleClick(event) {
    const target = event.target.closest("[data-action]");
    if (!target || !this.contains(target) || target.dataset.action === "save-event") {
      return;
    }
    this._handleAction(target.dataset.action, target.dataset);
  }

  async _handleAction(action, data) {
    switch (action) {
      case "refresh":
        this._form = null;
        await this._loadData();
        break;
      case "quick-log":
        await this._quickLog(data.eventType);
        break;
      case "open-create":
        this._openCreate(data.eventType);
        break;
      case "edit":
        this._openEdit(data.eventId);
        break;
      case "cancel-edit":
        this._form = null;
        this._render();
        break;
      case "delete":
        await this._deleteEvent(data.eventId);
        break;
      case "quick-filter":
        this._filters.quickFilter = this._filters.quickFilter === data.quickFilter
          ? ""
          : data.quickFilter;
        this._filters.eventType = "";
        this._render();
        break;
      case "clear-filters":
        this._filters = { eventType: "", start: "", end: "", quickFilter: "" };
        this._render();
        break;
    }
  }

  _handleChange(event) {
    const target = event.target;
    const action = target.dataset.action;
    if (action === "child-select") {
      this._selectedChildId = target.value;
      this._events = [];
      this._form = null;
      this._filters = { eventType: "", start: "", end: "", quickFilter: "" };
      this._loadData();
      this._render();
      return;
    }
    if (action === "filter-type") {
      this._filters.eventType = target.value;
      this._filters.quickFilter = "";
      this._render();
      return;
    }
    if (action === "form-type" && this._form) {
      const previous = this._form;
      const replacement = createFormState({
        eventType: target.value,
        childId: previous.childId,
        caregiver: previous.caregiver,
        events: this._events,
      });
      this._form = {
        ...replacement,
        mode: previous.mode,
        eventId: previous.eventId,
        timestamp: previous.timestamp,
        caregiver: previous.caregiver,
        comment: previous.comment,
      };
      this._render();
      return;
    }
    if (action === "medication-preset" && this._form && target.value !== "") {
      const presets = medicationPresets(this._events);
      this._form.fields = { ...presets[Number(target.value)] };
      this._render();
      return;
    }
    this._handleInput(event);
    if (target.dataset.filter) {
      this._render();
    }
  }

  _handleInput(event) {
    const target = event.target;
    if (target.dataset.filter) {
      this._filters[target.dataset.filter] = target.value;
      return;
    }
    if (!this._form || !target.dataset.field) {
      return;
    }
    if (target.dataset.scope === "fields") {
      this._form.fields[target.dataset.field] = target.value;
    } else {
      this._form[target.dataset.field] = target.value;
    }
  }

  async _handleSubmit(event) {
    if (event.target.dataset.action !== "save-event" || !this._form) {
      return;
    }
    event.preventDefault();
    const form = this._form;
    const editing = form.mode === "edit";
    const data = {
      child_id: form.childId,
      type: form.type,
      fields: serializeFormFields(form.type, form.fields),
      timestamp: fromDatetimeLocal(form.timestamp),
      comment: form.comment || null,
    };
    if (editing || form.caregiver) {
      data.caregiver = form.caregiver;
    }
    if (editing) {
      data.event_id = form.eventId;
    }
    await this._callService(
      editing ? "update_event" : "log_event",
      data,
      this._tr.labels.eventSaved,
    );
  }

  _openCreate(eventType) {
    this._form = createFormState({
      eventType,
      childId: this._selectedChildId,
      caregiver: this._hass.user?.name ?? "",
      events: this._events,
    });
    this._render();
  }

  _openEdit(eventId) {
    const event = this._events.find((item) => item.id === eventId);
    if (!event) {
      return;
    }
    this._form = createFormState({ event, events: this._events });
    this._render();
  }

  async _quickLog(eventType) {
    const fields = quickLogFields(this._events, eventType);
    if (!fields) {
      this._openCreate(eventType);
      return;
    }
    const data = {
      child_id: this._selectedChildId,
      type: eventType,
      fields,
    };
    if (this._hass.user?.name) {
      data.caregiver = this._hass.user.name;
    }
    await this._callService("log_event", data, this._tr.labels.eventSaved);
  }

  async _deleteEvent(eventId) {
    if (!window.confirm(this._tr.labels.deleteConfirm)) {
      return;
    }
    await this._callService(
      "delete_event",
      { event_id: eventId },
      this._tr.labels.eventDeleted,
    );
  }

  async _callService(service, data, successMessage) {
    this._error = "";
    this._success = "";
    try {
      await this._hass.callService("infant_care", service, data);
      this._form = null;
      await this._loadData();
      this._success = successMessage;
    } catch (error) {
      console.error("Infant Care service call failed", error);
      this._error = this._tr.errors.requestFailed;
    }
    this._render();
  }
}

if (!customElements.get("infant-care-card")) {
  customElements.define("infant-care-card", InfantCareCard);
}

window.customCards = window.customCards ?? [];
if (!window.customCards.some((card) => card.type === "infant-care-card")) {
  window.customCards.push({
    type: "infant-care-card",
    name: de.card.name,
    description: de.card.description,
  });
}
