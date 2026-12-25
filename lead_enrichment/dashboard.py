"""Build a portable offline dashboard from an enrichment report."""

import argparse
import json
from pathlib import Path

WEB = Path(__file__).with_name("web")
SAMPLE = WEB.parents[1] / "sample_output.json"


def build(source: Path, destination: Path) -> None:
    if destination.suffix.lower() != ".html" or destination.resolve() == source.resolve():
        raise ValueError("Choose a separate .html destination")
    data = json.loads(source.read_text(encoding="utf-8"))
    payload = json.dumps(data, allow_nan=False).replace("<", "\\u003c")
    template = (WEB / "index.html").read_text(encoding="utf-8")
    for name in ("style.css", "app.js"):
        template = template.replace("{{" + name + "}}", (WEB / name).read_text(encoding="utf-8"))
    label = "Sample report" if source.resolve() == SAMPLE.resolve() else "Saved report"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(template.replace("{{label}}", label).replace("{{data}}", payload),
                           encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, nargs="?", default=SAMPLE)
    parser.add_argument("-o", "--output", type=Path, default=Path("dashboard.html"))
    args = parser.parse_args()
    try:
        build(args.report, args.output)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(args.output.resolve().as_uri())
