import json
from pathlib import Path

import yaml

from custom_components.infant_care import CARD_DIR, async_setup
from custom_components.infant_care.const import (
    CARD_URL_PATH,
    EVENT_TYPES,
    SERVICE_ACKNOWLEDGE_TIMER,
    SERVICE_CANCEL_TIMER,
    SERVICE_DELETE_EVENT,
    SERVICE_LOG_EVENT,
    SERVICE_PAUSE_TIMER,
    SERVICE_RESUME_TIMER,
    SERVICE_SNOOZE_TIMER,
    SERVICE_START_TIMER,
    SERVICE_UPDATE_EVENT,
)

ROOT = Path(__file__).resolve().parents[1]


async def test_card_static_path_serves_packaged_files(hass) -> None:
    await async_setup(hass, {})

    assert len(hass.http.static_paths) == 1
    config = hass.http.static_paths[0]
    assert config.url_path == CARD_URL_PATH
    assert Path(config.path) == CARD_DIR
    assert config.cache_headers is False
    assert (CARD_DIR / "infant-care-card.js").is_file()
    assert (CARD_DIR / "translations" / "de.js").is_file()


def test_hacs_metadata_matches_integration_manifest() -> None:
    metadata = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    manifest = json.loads(
        (
            ROOT
            / "custom_components"
            / "infant_care"
            / "manifest.json"
        ).read_text(encoding="utf-8")
    )

    assert metadata["name"] == manifest["name"]
    assert metadata["content_in_root"] is False
    assert set(manifest["dependencies"]) == {
        "frontend",
        "http",
        "lovelace",
        "websocket_api",
    }
    for key in (
        "domain",
        "documentation",
        "issue_tracker",
        "codeowners",
        "name",
        "version",
    ):
        assert key in manifest
    assert (
        ROOT
        / "custom_components"
        / manifest["domain"]
        / "manifest.json"
    ).is_file()


def test_services_metadata_matches_translations_and_schemas() -> None:
    integration_dir = ROOT / "custom_components" / "infant_care"
    metadata = yaml.safe_load(
        (integration_dir / "services.yaml").read_text(encoding="utf-8")
    )
    strings = json.loads(
        (integration_dir / "strings.json").read_text(encoding="utf-8")
    )
    german = json.loads(
        (integration_dir / "translations" / "de.json").read_text(
            encoding="utf-8"
        )
    )

    assert strings == german
    assert set(metadata) == {
        SERVICE_LOG_EVENT,
        SERVICE_UPDATE_EVENT,
        SERVICE_DELETE_EVENT,
        SERVICE_START_TIMER,
        SERVICE_SNOOZE_TIMER,
        SERVICE_CANCEL_TIMER,
        SERVICE_PAUSE_TIMER,
        SERVICE_RESUME_TIMER,
        SERVICE_ACKNOWLEDGE_TIMER,
    }
    expected_required = {
        SERVICE_LOG_EVENT: {"child_id", "type", "fields"},
        SERVICE_UPDATE_EVENT: {"event_id"},
        SERVICE_DELETE_EVENT: {"event_id"},
        SERVICE_START_TIMER: {
            "child_id",
            "label",
            "duration",
            "target",
        },
        SERVICE_SNOOZE_TIMER: {"timer_id"},
        SERVICE_CANCEL_TIMER: {"timer_id"},
        SERVICE_PAUSE_TIMER: {"timer_id"},
        SERVICE_RESUME_TIMER: {"timer_id"},
        SERVICE_ACKNOWLEDGE_TIMER: {"timer_id"},
    }
    for service_name, definition in metadata.items():
        translated = strings["services"][service_name]
        assert translated["name"]
        assert translated["description"]
        assert set(definition["fields"]) == set(translated["fields"])
        for field_name in definition["fields"]:
            assert translated["fields"][field_name]["name"]
        required = {
            field_name
            for field_name, field in definition["fields"].items()
            if field.get("required")
        }
        assert required == expected_required[service_name]

    selector = metadata[SERVICE_LOG_EVENT]["fields"]["type"]["selector"][
        "select"
    ]
    assert set(selector["options"]) == set(EVENT_TYPES)
    option_translations = strings["selector"][selector["translation_key"]][
        "options"
    ]
    assert set(option_translations) == set(EVENT_TYPES)


def test_alert_entities_and_notification_templates_are_translated() -> None:
    integration_dir = ROOT / "custom_components" / "infant_care"
    strings = json.loads(
        (integration_dir / "strings.json").read_text(encoding="utf-8")
    )

    for step in ("add_child", "edit_child_details"):
        assert strings["options"]["step"][step]["data"]["alert_targets"]
    assert set(strings["entity"]["binary_sensor"]) == {
        "fever_alert",
        "dehydration_alert",
    }
    for key in ("alert_title", "fever_alert", "dehydration_alert"):
        assert strings["common"][key]
