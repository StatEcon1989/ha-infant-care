import test from "node:test";
import assert from "node:assert/strict";

import { createFormState } from "../model.js";
import de from "../translations/de.js";

class FakeHTMLElement {
  constructor() {
    this.innerHTML = "";
    this._dialog = null;
  }

  querySelector(selector) {
    if (selector === ".event-dialog" && this.innerHTML.includes("<dialog class=\"event-dialog\"")) {
      return this._dialog;
    }
    return null;
  }
}

let CardClass;
globalThis.HTMLElement = FakeHTMLElement;
globalThis.customElements = {
  get: () => undefined,
  define: (name, constructor) => {
    CardClass = constructor;
  },
};
globalThis.window = { customCards: [] };

await import("../infant-care-card.js");

function createCard() {
  const card = new CardClass();
  card._children = [{ id: "child-1", name: "Ada" }];
  card._selectedChildId = "child-1";
  card._tr = de;
  return card;
}

test("diaper opens the form while feeding keeps quick logging", () => {
  const card = createCard();
  card._render();

  assert.match(card.innerHTML, /data-action="open-create" data-event-type="diaper"/);
  assert.match(card.innerHTML, /data-action="quick-log" data-event-type="breastfeeding"/);
  assert.match(card.innerHTML, /data-action="quick-log" data-event-type="bottle"/);
  assert.match(card.innerHTML, /data-action="open-create" data-event-type="temperature"/);
});

test("event form focuses the dialog instead of the type dropdown", () => {
  const card = createCard();
  const listeners = {};
  const dialog = {
    open: false,
    focused: false,
    addEventListener: (type, callback) => {
      listeners[type] = callback;
    },
    showModal: () => {
      dialog.open = true;
    },
    focus: () => {
      dialog.focused = true;
    },
  };
  card._dialog = dialog;
  card._form = createFormState({ eventType: "diaper" });

  card._render();

  assert.equal(dialog.open, true);
  assert.equal(dialog.focused, true);
  assert.equal(typeof listeners.close, "function");
  assert.match(card.innerHTML, /<dialog class="event-dialog"/);
  assert.match(card.innerHTML, /tabindex="-1" autofocus/);

  listeners.close();

  assert.equal(card._form, null);
  assert.doesNotMatch(card.innerHTML, /<dialog class="event-dialog"/);
});

function deferred() {
  let resolve;
  const promise = new Promise((resolvePromise) => {
    resolve = resolvePromise;
  });
  return { promise, resolve };
}

function careEvent(id, childId) {
  return {
    id,
    child_id: childId,
    type: "diaper",
    timestamp: "2025-01-02T10:00:00Z",
    caregiver: "Alex",
    comment: null,
    fields: { state: childId === "child-1" ? "wet" : "dirty" },
    duration_minutes: null,
  };
}

async function flushMicrotasks() {
  for (let index = 0; index < 8; index += 1) {
    await Promise.resolve();
  }
}

test("a stale request cannot show another child's events", async () => {
  const card = createCard();
  const children = [
    { id: "child-1", name: "Ada" },
    { id: "child-2", name: "Ben" },
  ];
  card._children = children;
  const firstEvents = deferred();
  const secondEvents = deferred();
  const requestedChildIds = [];
  card._hass = {
    callWS: (request) => {
      if (request.type === "infant_care/config/get") {
        return Promise.resolve({ language: "de", children });
      }
      if (request.type === "infant_care/events/list") {
        requestedChildIds.push(request.child_id);
        return request.child_id === "child-1"
          ? firstEvents.promise
          : secondEvents.promise;
      }
      throw new Error("unexpected request");
    },
  };

  const firstLoad = card._loadData();
  await flushMicrotasks();
  card._selectedChildId = "child-2";
  const secondLoad = card._loadData();
  await flushMicrotasks();

  secondEvents.resolve([careEvent("second-event", "child-2")]);
  firstEvents.resolve([careEvent("first-event", "child-1")]);
  await Promise.all([firstLoad, secondLoad]);

  assert.deepEqual(requestedChildIds, ["child-1", "child-2"]);
  assert.deepEqual(card._events.map((event) => event.id), ["second-event"]);
  assert.equal(card._events[0].child_id, "child-2");
});
