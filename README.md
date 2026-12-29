# Infant Care for Home Assistant

[![Tests](https://github.com/StatEcon1989/ha-infant-care/actions/workflows/tests.yml/badge.svg)](https://github.com/StatEcon1989/ha-infant-care/actions/workflows/tests.yml)
[![GitHub release](https://img.shields.io/github/v/release/StatEcon1989/ha-infant-care?sort=semver)](https://github.com/StatEcon1989/ha-infant-care/releases)

A fully local custom Home Assistant integration for logging and tracking infant care data. The integration is intended for Home Assistant in Docker on a Raspberry Pi and does not require Supervisor, add-ons, cloud services, or an external database.

## Current status

This release implements **Phase 1: Component skeleton**:

- UI-based setup with a German language selector prepared for future languages.
- Multiple Store-backed child profiles with add and edit options flows.
- Versioned local persistence.
- Integration service registration and removal lifecycle.
- German config and options flow translations.

Care logging, dashboard cards, timers, health alerts, voice intents, and NFC automation are implemented in later phases and are not available yet.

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

## Storage

Data is stored locally through Home Assistant's Store API in `.storage/infant_care`. Storage version 1 contains the integration language and child profiles. Dates are stored as ISO `YYYY-MM-DD` values, temperatures as numeric °C values, and dehydration windows as integer hours. Unit conversion and display handling remain separate from stored values so additional units can be introduced later without migrating measurements.

## Services

Phase 1 includes the service registration lifecycle but no public service calls. `log_event`, `update_event`, and `delete_event` are introduced with core logging in Phase 2; timer services follow in Phase 4.

## Tests

Install the test dependencies and run the full suite:

```bash
python -m pip install -r requirements_test.txt
python -m pytest tests/
```

The suite uses a mocked Home Assistant core and does not require a running Home Assistant instance.

## Changelog

User-facing changes and bug fixes are tracked in [CHANGELOG.md](CHANGELOG.md).
