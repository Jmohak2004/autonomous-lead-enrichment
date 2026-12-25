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
