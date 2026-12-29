# Infant Care for Home Assistant

[![Tests](https://github.com/StatEcon1989/ha-infant-care/actions/workflows/tests.yml/badge.svg)](https://github.com/StatEcon1989/ha-infant-care/actions/workflows/tests.yml)
[![Coverage](docs/badges/coverage.svg)](https://github.com/StatEcon1989/ha-infant-care/actions/workflows/tests.yml)
[![GitHub release](https://img.shields.io/github/v/release/StatEcon1989/ha-infant-care?sort=semver)](https://github.com/StatEcon1989/ha-infant-care/releases)

A fully local custom Home Assistant integration for logging and tracking infant care data. The integration is intended for Home Assistant in Docker on a Raspberry Pi and does not require Supervisor, add-ons, cloud services, or an external database.

## Current status

This release implements **Phase 1: Component skeleton**, **Phase 2: Core logging**, **Phase 3: Dashboard card**, and **Phase 4: Timers**:

- UI-based setup with a German language selector prepared for future languages.
- Multiple Store-backed child profiles with add and edit options flows.
- Logging, editing, and deletion for every care event type.
- Versioned local persistence with migration from storage versions 1 and 2.
- Per-child sensors and the `infant_care_event_logged` event-bus event.
- A local German dashboard card with quick logging, timeline editing, filters, and quick answers.
- Authenticated config and event-history WebSocket APIs for the card.
- Parallel integration-managed timers with pause/resume, snooze, cancellation, acknowledgement, repeated escalation, German notifications, timer entities, and the `infant_care_timer_fired` event-bus event.

Health alerts, voice intents, and NFC automation are implemented in later phases and are not available yet. Timers are controlled through their services and entities; the Phase 3 dashboard card does not yet include timer controls.

## Installation

### Integration

Home Assistant 2024.7 or newer is required for the packaged card's static-path API.

**HACS:** add `https://github.com/StatEcon1989/ha-infant-care` as a custom repository in the **Integration** category, install **Infant Care**, and restart Home Assistant.

**Manual:** copy `custom_components/infant_care/` into the `custom_components/` directory of your Home Assistant configuration and restart Home Assistant.

### Dashboard card

1. Open **Settings > Devices & services > Add integration** and select **Infant Care**. Once the config entry is loaded, the integration automatically creates or updates a storage-backed Lovelace resource for the packaged card. Dashboards using YAML resource mode use the frontend-module fallback instead. No manual entry under **Settings > Dashboards > Resources** is needed.
2. Add a card of type `custom:infant-care-card` to a dashboard. The optional `child_id` setting selects the initial child.

After an update, restart Home Assistant and hard-refresh the browser so the new module is loaded. If you previously added `/infant_care/card/infant-care-card.js` manually as a dashboard resource, the integration adopts and updates that entry instead of creating a duplicate. Remove any additional duplicate entries manually.

The integration serves the packaged card locally from `custom_components/infant_care/www/infant-care-card/`; no separate `www` copy, external resource, or manual resource import is needed. Release automation and catalog branding remain planned for Phase 7.

## Configuration

During setup, select the integration language. German (`de`) is the only language in this release.

After setup, open the integration's **Configure** dialog:

- **Add child profile** creates a profile with a name, date of birth, fever threshold, and dehydration window.
- **Edit child profile** changes an existing profile.
- **Change language** updates the integration language.

The default fever threshold is 38.0 °C and the default dehydration window is 6 hours. These are user-configured reminder settings, not medical recommendations. This release uses metric units only: °C, kg, cm, and ml.

## Dashboard card

The vanilla-JavaScript card uses only local modules and authenticated Home Assistant WebSocket/service calls. It provides:

- Large, labeled icon buttons for every event type.
- One-tap breastfeeding/bottle logging with the selected child's last-used values. The first breastfeeding or bottle entry opens a form so no feeding amount or duration is assumed; later entries reuse those values.
- Diaper logging opens a type selector with **Pipi**, **Kacka**, and **Pipi und Kacka**, preselected to the child's last-used type. Stored values remain `wet`, `dirty`, and `both`.
- Create and edit forms open in a modal popup instead of expanding below the dashboard card.
- Numeric steppers, medication presets from previous entries, and an optional comment field collapsed by default.
- A child selector only when multiple profiles exist. The caregiver defaults to the logged-in HA user and quick-log timestamps default to now.
- A newest-first timeline with labeled edit and delete actions.
- Child, event-type, and inclusive time-range filters, plus one-tap quick answers for the last diaper, feeding, medication, or temperature.

All card labels and messages live in `custom_components/infant_care/www/infant-care-card/translations/de.js`. User content is HTML-escaped before rendering.

## Care event services

### `infant_care.log_event`

Required data:

- `child_id`: ID of an existing child profile.
- `type`: one of the event types below.
- `fields`: event-specific values below.

Optional data:

- `timestamp`: event time; defaults to now.
- `caregiver`: free-text caregiver; defaults to the logged-in HA user's name or ID, then `system`.
- `comment`: optional comment.

### `infant_care.update_event`

Requires `event_id`. Accepts optional `child_id`, `type`, `fields`, `timestamp`, `caregiver`, and `comment` values. Omitted values remain unchanged; a null `comment` clears the comment. Changing `type` requires fields valid for the new type.

### `infant_care.delete_event`

Requires `event_id` and permanently deletes that entry.

### Event types and fields

| Type | Fields |
| --- | --- |
| `diaper` | `state`: `wet`, `dirty`, or `both` |
| `temperature` | `value` in °C; `site`: `axillary`, `forehead`, `rectal`, or `ear` |
| `weight` | `value` in kg |
| `height` | `value` in cm |
| `medication` | `name` and `dosage` |
| `breastfeeding` | `side`: `left`, `right`, or `both`; `duration_minutes` |
| `bottle` | `amount` in ml |
| `solids` | `food` description |
| `sleep` | `start` and optional `end` timestamps |

Timestamps are stored as UTC ISO values. Measurements are stored in canonical metric units, separately from future display conversion. An open sleep event has no `end` and represents ongoing sleep. Ended sleep events include a calculated `duration_minutes` value in their stored and event-bus representation.

## Timer services

All timer durations are positive whole numbers of **seconds**. Multiple timers can run in parallel for the same child or different children. Notification targets are notify services: use either a bare name such as `mobile_app_pixel` or a full service ID such as `notify.mobile_app_pixel`.

### `infant_care.start_timer`

Required data:

- `child_id`: ID of an existing child profile.
- `label`: non-empty timer label used in entity names and German notifications.
- `duration`: countdown duration in seconds.
- `target`: non-empty list of notify services for the initial alert.

Optional data:

- `escalation_window`: seconds between repeated alerts; defaults to `300`.
- `escalation_target`: additional notify services for escalations; defaults to an empty list.

The service supports response data and returns `{"timer_id": "<id>"}`. For example:

```yaml
action: infant_care.start_timer
response_variable: feeding_timer
data:
  child_id: "CHILD_ID"
  label: "Fütterung"
  duration: 300
  target:
    - mobile_app_pixel
  escalation_window: 300
  escalation_target:
    - desktop
```

Within the same script or automation run, `feeding_timer.timer_id` contains the new timer's ID for use by the other timer services.

### Other timer services

- `infant_care.snooze_timer`: requires `timer_id`; optional `duration` defaults to `60` seconds. Snoozing sets a new end time and stops any pending escalation, including for a fired timer.
- `infant_care.cancel_timer`: requires `timer_id` and permanently removes a timer in any state.
- `infant_care.pause_timer`: requires `timer_id` and pauses a running or snoozed timer while preserving its remaining seconds and previous status.
- `infant_care.resume_timer`: requires `timer_id` and resumes a paused timer with its preserved remaining time and previous running/snoozed status.
- `infant_care.acknowledge_timer`: requires `timer_id`, is valid only for a fired timer, and removes it to stop escalation.

At the initial end time, the timer fires and notifies `target`. If it is not acknowledged, cancelled, or snoozed, the alert repeats after every `escalation_window`; escalation notifications go to the combined `target` and `escalation_target` lists. Fired timers remain stored until acknowledged or cancelled.

## Sensors

Each child profile receives its own device and these sensors:

- Last diaper change, last feeding (breast, bottle, or solids), and last medication as timestamp sensors with event attributes.
- Last temperature in °C, last weight in kg, and last height in cm as measurement sensors suitable for Recorder graphs.
- Current sleep state as a translated enum sensor: awake or sleeping, refreshed as time passes.
- Active timer count, including running, paused, snoozed, and fired timers. Fired timers count until acknowledged or cancelled.

Every stored timer also receives three entities on its child's device: remaining seconds, end time, and translated status (`running`, `paused`, `fired`, or `snoozed`). A paused timer has no end time and reports its preserved remaining seconds. Timer entities are added and removed dynamically with the timer. Entity states refresh each second without writing storage each second.

Care sensors update immediately after logging, editing, or deleting an event. Event queries support child, type, and inclusive time-range filters for the dashboard.

## Event bus

`infant_care_event_logged` fires after a successful `log_event` call. Its payload contains `id`, `child_id`, `type`, `timestamp`, `caregiver`, `fields`, `comment`, and calculated `duration_minutes` for ended sleep events.

`infant_care_timer_fired` fires at the initial timer expiry and after every escalation. Its payload contains the stored timer fields, including `id`, `child_id`, `label`, `status`, `end_time`, targets, and escalation settings, plus `escalation`: `false` for the initial alert and `true` for repeats.

## Card WebSocket API

Authenticated dashboard clients can use these commands:

- `infant_care/config/get` returns the integration `language` and all `children` profiles.
- `infant_care/events/list` returns chronologically sorted event dictionaries. Optional filters are `child_id`, `event_type`, `start`, and `end`; time-range bounds are inclusive.

The commands read the same local store as the services and sensors. They do not expose a new cloud endpoint or database.

## Storage

Data is stored locally through Home Assistant's Store API in `.storage/infant_care`. Storage version 3 contains the integration language, child profiles, care events, and timers. Loading version 1 or 2 data preserves existing profiles and events and adds the collections introduced by later versions. Event queries, dashboard requests, and timers are isolated by `child_id`.

Running and snoozed timers recover from their persisted end times after a restart. Paused timers preserve their remaining seconds and previous status; fired timers preserve their escalation deadline. Overdue timers fire or escalate on the first scheduler tick after startup. Storage is written on state transitions, not on every countdown tick.

Disabling, reloading, and updating the integration preserve all data. Deleting the **Infant Care** config entry under **Settings > Devices & services** permanently deletes the stored profiles, logs, and timers.

To uninstall and erase all data, delete the config entry **before** removing the repository from Marketplace/HACS. Removing only the Marketplace files does not run the integration's cleanup and leaves `.storage/infant_care` and the registered Lovelace resource untouched.

## Tests

Install the test dependencies and run the full suite:

```bash
python -m pip install -r requirements_test.txt
python -m pytest tests/
node --test custom_components/infant_care/www/infant-care-card/tests/*.test.js
```

The Python suite uses a mocked Home Assistant core and does not require a running Home Assistant instance. Timer tests advance explicit timestamps to cover parallel timers, persistence and restart recovery, pause/resume, snooze, cancellation, firing, repeated escalation, and acknowledgement deterministically. The card tests use Node's built-in test runner and require no npm packages. Both suites run in GitHub Actions.

To regenerate the local coverage badge after changing code or tests:

```bash
python -m pytest tests/ \
  --cov=custom_components/infant_care \
  --cov-report=json:coverage.json
python scripts/coverage_badge.py --coverage-json coverage.json
```

CI runs the same coverage measurement and checks that the committed badge is current. The badge measures the Python integration code; the vanilla-JavaScript card is tested separately with Node.

## Changelog

User-facing changes and bug fixes are tracked in [CHANGELOG.md](CHANGELOG.md).
