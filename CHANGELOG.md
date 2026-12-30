# Changelog

## Unreleased

## 0.0.10

- Prevented the event-type dropdown from opening automatically by giving the modal dialog initial focus.
- Marked required card fields with asterisks and native required validation while leaving optional fields unmarked.
- Styled the add/save submit action with the Home Assistant theme's primary color.

## 0.0.9

- Added per-child temperature-threshold and dehydration-window alerts with optional notify-service targets and German notifications.
- Added fever and dehydration binary sensors plus the `infant_care_alert_triggered` event-bus event.
- Added deterministic dehydration-window reset, expiry, edit/delete recalculation, and restart deduplication behavior.
- Added storage version 4 with per-child alert targets and persisted alert state, migrating versions 1–3 without losing existing data.

## 0.0.8

- Added persistent, parallel countdown timers with six services for starting, snoozing, cancelling, pausing, resuming, and acknowledging timers.
- Added per-timer remaining-time, end-time, and status entities plus per-child active timer counts.
- Added German timer notifications, repeated escalation with optional additional notify targets, and the `infant_care_timer_fired` event-bus event.
- Added storage version 3 with timer persistence, restart recovery, and migration from versions 1 and 2.

## 0.0.7

- Fixed automatic card loading by managing a storage-backed Lovelace resource, adopting existing manual card URLs without duplication and retaining the frontend-module fallback for YAML resource mode.

## 0.0.6

- Fixed integration setup by using Home Assistant's module-level loader API when registering the dashboard card.

## 0.0.5

- Fixed a card request race that could show one child's events under another child after switching profiles.
- Deleting the Infant Care config entry now permanently removes stored child profiles and logs; disabling, reloading, and updating preserve them.

## 0.0.4

- Registered the packaged dashboard card automatically after integration setup, removing the manual dashboard-resource import.
- Moved create and edit forms into modal popups.
- Added diaper type selection with the German labels Pipi, Kacka, and Pipi und Kacka instead of always logging a wet diaper.
- Fixed HACS installation by adding repository metadata and packaging the dashboard card inside the integration.
- Added missing service metadata and root translation strings so Home Assistant loads services and config flows correctly.
- Fixed child-profile forms by removing the custom schema validator that Probatio could not serialize.
- Fixed child-profile date fields by using a Home Assistant date selector that Probatio can serialize.

## 0.0.3

- Added the local German dashboard card with quick logging, timeline editing, filters, and quick answers.
- Added authenticated config and event-history WebSocket APIs for the card.
- Added Node-based card tests to CI alongside the Python suite.

## 0.0.2

- Added logging, editing, and deletion services for all care event types.
- Added versioned event storage with migration from storage version 1.
- Added per-child care sensors and the `infant_care_event_logged` event-bus event.
- Added German sensor names, sleep states, and service error messages.
- Added a locally generated test-coverage badge and CI freshness check.

## 0.0.1

- Added the Infant Care integration manifest and UI setup flow.
- Added German options flows for adding and editing child profiles and selecting the integration language.
- Added versioned local Store persistence for language and child profiles.
- Added the integration service registration lifecycle.
- Added mocked-Home Assistant unit tests for Phase 1.
- Added a pytest GitHub Actions workflow and repository status badges.
