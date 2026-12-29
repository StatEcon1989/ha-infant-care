import json
from pathlib import Path

from custom_components.infant_care import CARD_DIR, async_setup
from custom_components.infant_care.const import CARD_URL_PATH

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
    assert set(manifest["dependencies"]) == {"http", "websocket_api"}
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
