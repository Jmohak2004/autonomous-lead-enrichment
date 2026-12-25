"""Domain intake for batch jobs."""

import csv
from pathlib import Path


def read_domains(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if path.suffix.lower() == ".csv":
            rows = csv.DictReader(stream, strict=True)
            field = next((key for key in rows.fieldnames or [] if key.strip().lower() == "domain"), None)
            if not field:
                raise ValueError("CSV needs a domain column")
            return [value for row in rows if (value := (row[field] or "").strip())]
        return [value for line in stream if (value := line.partition("#")[0].strip())]
