# Implementation Plan: Infant Care Integration for Home Assistant

## 1. Goal

A custom Home Assistant integration for logging and tracking infant care data points with timestamps, plus integration-managed countdown timers that alert selected devices. Designed for quick one-handed logging by multiple caregivers in a family household. All data stays local.

## 2. Constraints

- Home Assistant runs as a Docker container on a Raspberry Pi 5. No Supervisor, no classic add-ons.
- Everything must run locally. No cloud services.
- Household language is German. Voice control uses a local Parakeet TDT v3 STT setup with Home Assistant Assist.
- Integration language is configurable during setup (config flow option). This release ships German only; additional languages are planned for future releases. The language setting covers UI card labels, voice intent sentences, and notifications.
- Primary configuration style in the household is YAML, but the integration itself should be configurable via the UI where sensible.

## 3. Architecture

- Integration type: custom component at `custom_components/infant_care/`, distributed via a GitHub repository and installed with HACS or manual copy.
- Storage: Home Assistant `.storage` JSON (Store API). No external database, no separate container.
- UI: one custom dashboard card (frontend panel card) for fast logging, plus standard history graphs.
- Timers: managed inside the integration, not via HA timer helpers, to support snooze, escalation, and per-timer device selection.
- Voice: Assist intent sentences (German) mapped to integration services.
- NFC: tags write URLs or tag IDs that trigger HA scripts calling integration services.

## 4. Data Model

### Child profile

- id, name, date of birth
- fever threshold (default 38.0 C, configurable per child)
- dehydration window (hours without wet diaper or feeding before alert, default 6 h, configurable per child)

Multiple child profiles supported. All entities and cards are scoped per child.

### Care event

Common fields: id, child_id, type, timestamp (date + hh:mm), caregiver (free text or HA user), comment (optional).

Event types and their specific fields:

- diaper: wet, dirty, or both
- temperature: value in C, measurement site (axillary, forehead, rectal, ear)
- weight: value in kg
- height: value in cm
- medication: name, dosage
- breastfeeding: side (left, right, both), duration in minutes
- bottle: amount in ml
- solids: food description
- sleep: start and end timestamp, duration calculated automatically

Entries are fully editable and deletable after logging. Event queries and dashboard requests are isolated by `child_id`, including when a caregiver switches children while an earlier request is still running.

Disabling, reloading, and updating preserve stored data. Explicitly deleting the integration config entry permanently removes stored profiles and logs; removing only Marketplace/HACS files does not run this cleanup.

## 5. Functionality

### Usability requirements (applies to the whole UI)

- Self-explanatory components: every button carries a clear label and an icon, no hidden gestures, no ambiguous symbols.
- Minimal interaction for common event types: breastfeeding and bottle can be logged with a single tap using the values last used for that child. Diaper logging opens a type selector with **Pipi**, **Kacka**, and **Pipi und Kacka**, preselected to the last-used type. Defaults are timestamp now and caregiver logged-in user.
- Create and edit forms open in a modal popup. Installing the integration through the Marketplace also registers the packaged card automatically as a storage-backed Lovelace resource, with a frontend-module fallback for YAML resource mode and no manual resource import.
- Modal initial focus stays on the dialog rather than the event-type selector so the dropdown does not open automatically. Required fields have an asterisk and native required validation; the add/save action uses the theme's primary color.
- Typing is the exception: numeric values use steppers or pickers, medication name and dosage are remembered per child and selectable from a short list instead of retyped.
- The comment field is always optional and collapsed by default.
- The child selector is only shown when more than one child profile exists.
- Configuration happens once during setup so that daily logging needs as few clicks and as little typing as possible.

### Logging

- Service `infant_care.log_event` with child, type, fields, optional comment, optional timestamp (default: now).
- Dashboard card: large buttons per event type, child selector, optional comment field, caregiver defaults to the logged-in HA user.
- Voice: German intent sentences, for example “Windel gewechselt”, “Kind hat getrunken, 120 Milliliter”, “Medikament gegeben”. Missing slots are queried by Assist or filled with defaults.
- NFC: a scanned tag calls a script that logs a predefined event (for example a tag at the changing table logs a diaper change for a selected child).

### Timers

- Service `infant_care.start_timer` with child, label, duration, and target devices (notify services).
- Multiple timers run in parallel per child (feeding timer and medication timer at the same time).
- Timer state exposed as entities: remaining time, end time, status (running, paused, fired, snoozed).
- Actions: snooze (configurable duration), cancel, pause/resume.
- Escalation: if a fired alert is not acknowledged within a configurable window, repeat the alert and optionally notify additional devices.
- Services: `infant_care.snooze_timer`, `infant_care.cancel_timer`, `infant_care.acknowledge_timer`.

### Health alerts (fever and dehydration only)

- Fever alert: a logged temperature at or above the child’s threshold triggers a notification to selected devices.
- Dehydration alert: if no wet diaper and no feeding (breast, bottle) is logged within the child’s dehydration window, trigger a notification. Reset the window on each relevant event.
- No medication interval warning in this version.

### History and review

- All events stored with timestamps, listable per child and per type.
- Dashboard card shows a chronological timeline per child with edit and delete actions.
- Filterable event list: filter by child, event type, and time range. Quick-filter chips for common questions answer things like “when was the last medication administered” with one tap, without scrolling through the full timeline.
- Standard HA recorder integration for graphing weight and height over time.

## 6. Entities and Services Summary

- Sensors per child: last diaper change, last feeding, last medication, last temperature, current sleep state, active timer count.
- Timer entities per active timer: remaining seconds, end time, status.
- Binary sensors per child: fever alert active, dehydration alert active.
- Services: log_event, update_event, delete_event, start_timer, snooze_timer, cancel_timer, pause_timer, resume_timer, acknowledge_timer.
- Events fired on the HA event bus for automation use: event logged, timer fired, alert triggered.

## 7. Implementation Phases

### Phase 1: Component skeleton

- manifest, config flow for adding and editing child profiles and selecting the integration language (German only in this release), Store-based persistence, service registration.

### Phase 2: Core logging

- log_event, update_event, delete_event, per-child sensors, event bus events.

### Phase 3: Dashboard card

- Custom card for quick logging and timeline with edit/delete.

### Phase 4: Timers

- Integration-managed timers with snooze, escalation, per-timer device targets, timer entities and services.
- **Implemented in 0.0.8:** all duration and escalation-window fields are positive whole seconds. Snooze defaults to 60 seconds and the escalation window to 300 seconds. `start_timer` optionally returns the new `timer_id` as response data.
- Notify targets accept bare notify-service names or full `notify.<service>` IDs. The initial alert uses `target`; every escalation uses the union of `target` and `escalation_target` and repeats each configured window until acknowledgement, cancellation, or snooze.
- Storage version 3 persists timers and migrates versions 1 and 2 without losing profiles or events. Running/snoozed timers restore from `end_time`; paused timers preserve remaining seconds and prior status; fired timers preserve `escalation_end`. Countdown entity refreshes do not write storage every second.
- Each stored timer exposes remaining-seconds, end-time, and status entities. Running, paused, snoozed, and fired timers count as active; fired timers remain stored until acknowledged or cancelled. `infant_care_timer_fired` fires for both initial expiry and every escalation, with an `escalation` boolean in its payload.

### Phase 5: Health alerts

- Fever threshold alert and dehydration window alert with per-child configuration.
- **Implemented in 0.0.9:** each child has an optional `alert_targets` list accepting bare notify-service names or full `notify.<service>` IDs. Binary sensors and `infant_care_alert_triggered` remain available when no target is configured.
- Every newly logged temperature at or above the child's threshold triggers a German notification and alert event. The fever binary sensor follows the latest temperature. Edits, deletion, and restarts recalculate state without replaying historical fever notifications.
- The dehydration window starts at profile creation or upgrade and resets to the latest wet/both diaper or breastfeeding/bottle timestamp. Dirty-only diapers, solids, and other event types do not reset it. Exactly reaching the window activates the binary sensor; only an inactive-to-active transition notifies, with no repeated escalation. Event edits/deletion recalculate the window.
- Storage version 4 persists alert targets, each child's dehydration origin/window, and the last evaluated active state so restarts do not duplicate notifications. Versions 1–3 migrate without losing profiles, events, or timers. Idle alert ticks do not write storage.

### Phase 6: Voice and NFC

- German Assist intent sentences and intent handlers, NFC tag scripts and documentation.

### Phase 7: Testing and release

- Unit tests for storage, timers, and alert logic, README with install and usage docs, HACS-compatible repository structure, versioned releases.
- **Integration branding:** add and validate `custom_components/infant_care/brand/icon.png` and `icon@2x.png`, with dark or logo variants where required, so the integration icon is visible in both HACS and Home Assistant. Local integration brand images require Home Assistant 2026.3 or newer; either raise and document the minimum Home Assistant version accordingly or provide a fallback through `home-assistant/brands` for older supported versions. Verify the icon in the HACS listing and under **Settings > Devices & services**, not only by checking that the files exist.
- **Release version display:** publish GitHub releases with semantic-version tags exactly matching the `version` in `custom_components/infant_care/manifest.json` (for example, tag `0.0.10` for manifest version `0.0.10`). Automate release creation and add CI validation that rejects tag/manifest mismatches. Generate release notes from `CHANGELOG.md` and verify that HACS update notifications show the actual version number rather than a commit hash.

## 8. Repository Structure for the Coding Agent

- `custom_components/infant_care/`: manifest.json, const.py, config_flow.py, store.py, services.py, timers.py, alerts.py, sensors.py, binary_sensor.py, intents.py, translations (de only in this release, further languages later).
- `custom_components/infant_care/brand/`: integration icons and logos displayed by HACS and Home Assistant.
- `custom_components/infant_care/www/infant-care-card/`: the dashboard card JavaScript, kept inside the integration so HACS installs it.
- `tests/`: pytest suite with mocked HA core.
- `docs/implementation-plan.md`: this authoritative implementation plan.
- `README.md`: installation, configuration, service reference, voice command list, NFC examples.
- `hacs.json` for HACS distribution.

## 9. Out of Scope for This Version

- CSV/PDF export for pediatrician visits.
- Medication minimum-interval warnings.
- Caregiver statistics and reports.
- UI and voice languages other than German (language selector is prepared in config flow).
- Selectable measurement units (metric, imperial) during setup. This release is metric only (C, kg, cm, ml); the config flow and data model should keep unit handling separate so imperial units can be added later without migrating stored values.

These are candidates for a later release and should not block the initial implementation.

The integration records and displays data only. It provides no medical recommendations, diagnoses, or interpretations. Alert thresholds are configured by the user and serve as reminders, not as medical guidance.
