"""Validated report interchange."""

import json
import tempfile
from pathlib import Path

from pydantic import TypeAdapter

from .models import Result


def read_results(path: Path) -> list[Result]:
    return TypeAdapter(list[Result]).validate_json(path.read_bytes())


def write_results(output: Path, results: list[Result]) -> None:
    """Replace the report only after the entire JSON file has been written."""
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=output.parent, delete=False,
        ) as handle:
            temporary = Path(handle.name)
            json.dump([result.model_dump(mode="json") for result in results],
                      handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def summary(rows: list[Result]) -> str:
    counts = [f"{sum(r.status == key for r in rows)} {key}" for key in ("ok", "partial", "failed")]
    coverage = sum(r.data_confidence_score for r in rows) / max(1, len(rows))
    tokens = sum(r.usage.input_tokens + r.usage.output_tokens for r in rows if r.usage)
    return f"{', '.join(counts)} | mean coverage {coverage:.0%} | {tokens:,} recorded tokens"
