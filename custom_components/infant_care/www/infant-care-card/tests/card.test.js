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

test("event form opens as a modal and closing it clears the form", () => {
  const card = createCard();
  const listeners = {};
  const dialog = {
    open: false,
    addEventListener: (type, callback) => {
      listeners[type] = callback;
    },
    showModal: () => {
      dialog.open = true;
    },
  };
  card._dialog = dialog;
  card._form = createFormState({ eventType: "diaper" });

  card._render();

  assert.equal(dialog.open, true);
  assert.equal(typeof listeners.close, "function");
  assert.match(card.innerHTML, /<dialog class="event-dialog"/);

  listeners.close();

  assert.equal(card._form, null);
  assert.doesNotMatch(card.innerHTML, /<dialog class="event-dialog"/);
});
