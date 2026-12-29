# Infant Care for Home Assistant

[![Tests](https://github.com/StatEcon1989/ha-infant-care/actions/workflows/tests.yml/badge.svg)](https://github.com/StatEcon1989/ha-infant-care/actions/workflows/tests.yml)
[![Coverage](docs/badges/coverage.svg)](https://github.com/StatEcon1989/ha-infant-care/actions/workflows/tests.yml)
[![GitHub release](https://img.shields.io/github/v/release/StatEcon1989/ha-infant-care?sort=semver)](https://github.com/StatEcon1989/ha-infant-care/releases)

A fully local custom Home Assistant integration for logging and tracking infant care data. The integration is intended for Home Assistant in Docker on a Raspberry Pi and does not require Supervisor, add-ons, cloud services, or an external database.

## Current status

This release implements **Phase 1: Component skeleton** and **Phase 2: Core logging**:

- UI-based setup with a German language selector prepared for future languages.
- Multiple Store-backed child profiles with add and edit options flows.
- Logging, editing, and deletion for every care event type.
- Versioned local persistence with migration from storage version 1.
- Per-child sensors and the `infant_care_event_logged` event-bus event.
- German config, entity, and service-error translations.

Dashboard cards, timers, health alerts, voice intents, and NFC automation are implemented in later phases and are not available yet.

## Installation

1. Copy `custom_components/infant_care/` into the `custom_components/` directory of your Home Assistant configuration.
2. Restart Home Assistant.
3. Open **Settings > Devices & services > Add integration** and select **Infant Care**.

HACS distribution metadata and release packaging are planned for Phase 7.

## Configuration

During setup, select the integration language. German (`de`) is the only language in this release.

After setup, open the integration's **Configure** dialog:

- **Add child profile** creates a profile with a name, date of birth, fever threshold, and dehydration window.
- **Edit child profile** changes an existing profile.
- **Change language** updates the integration language.

The default fever threshold is 38.0 °C and the default dehydration window is 6 hours. These are user-configured reminder settings, not medical recommendations. This release uses metric units only: °C, kg, cm, and ml.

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

## Sensors

Each child profile receives its own device and these sensors:

- Last diaper change, last feeding (breast, bottle, or solids), and last medication as timestamp sensors with event attributes.
- Last temperature in °C, last weight in kg, and last height in cm as measurement sensors suitable for Recorder graphs.
- Current sleep state as a translated enum sensor: awake or sleeping, refreshed as time passes.
- Active timer count. This is currently zero because timer management arrives in Phase 4.

Sensors update immediately after logging, editing, or deleting an event. Event queries support child, type, and inclusive time-range filters for the Phase 3 dashboard.

## Event bus

`infant_care_event_logged` fires after a successful `log_event` call. Its payload contains `id`, `child_id`, `type`, `timestamp`, `caregiver`, `fields`, `comment`, and calculated `duration_minutes` for ended sleep events.

## Storage

Data is stored locally through Home Assistant's Store API in `.storage/infant_care`. Storage version 2 contains the integration language, child profiles, and care events. Loading version 1 data automatically preserves existing profiles and adds an empty event collection.

## Tests

Install the test dependencies and run the full suite:

```bash
python -m pip install -r requirements_test.txt
python -m pytest tests/
```

The suite uses a mocked Home Assistant core and does not require a running Home Assistant instance. The same suite runs in GitHub Actions.

To regenerate the local coverage badge after changing code or tests:

```bash
python -m pytest tests/ \
  --cov=custom_components/infant_care \
  --cov-report=json:coverage.json
python scripts/coverage_badge.py --coverage-json coverage.json
```

CI runs the same coverage measurement and checks that the committed badge is current.

## Changelog

User-facing changes and bug fixes are tracked in [CHANGELOG.md](CHANGELOG.md).
