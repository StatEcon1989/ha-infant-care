import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BADGE_PATH = ROOT / "docs" / "badges" / "coverage.svg"


def _color(percent: float) -> str:
    if percent >= 90:
        return "#4c1"
    if percent >= 75:
        return "#97ca00"
    if percent >= 50:
        return "#dfb317"
    return "#e05d44"


def _render(percent: float) -> str:
    message = f"{percent:.1f}%"
    color = _color(percent)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="140" height="20"
    role="img" aria-label="coverage: {message}">
  <title>coverage: {message}</title>
  <linearGradient id="s" x2="0" y2="100%">
    <stop offset="0" stop-color="#bbb" stop-opacity=".1"/>
    <stop offset="1" stop-opacity=".1"/>
  </linearGradient>
  <clipPath id="r">
    <rect width="140" height="20" rx="3" fill="#fff"/>
  </clipPath>
  <g clip-path="url(#r)">
    <rect width="70" height="20" fill="#555"/>
    <rect x="70" width="70" height="20" fill="{color}"/>
    <rect width="140" height="20" fill="url(#s)"/>
  </g>
  <g fill="#fff" text-anchor="middle"
      font-family="Verdana,Geneva,sans-serif" font-size="11">
    <text x="35" y="15" fill="#010101" fill-opacity=".3">coverage</text>
    <text x="35" y="14">coverage</text>
    <text x="105" y="15" fill="#010101" fill-opacity=".3">{message}</text>
    <text x="105" y="14">{message}</text>
  </g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--coverage-json", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    data = json.loads(args.coverage_json.read_text(encoding="utf-8"))
    percent = float(data["totals"]["percent_covered"])
    rendered = _render(percent)

    if args.check:
        if (
            not BADGE_PATH.exists()
            or BADGE_PATH.read_text(encoding="utf-8") != rendered
        ):
            raise SystemExit(
                "Coverage badge is stale; regenerate it with "
                "scripts/coverage_badge.py."
            )
        print(f"Coverage badge is current: {percent:.1f}%")
        return

    BADGE_PATH.parent.mkdir(parents=True, exist_ok=True)
    BADGE_PATH.write_text(rendered, encoding="utf-8")
    print(f"Wrote {BADGE_PATH.relative_to(ROOT)}: {percent:.1f}%")


if __name__ == "__main__":
    main()
