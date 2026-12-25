"""Domain intake for batch jobs."""

from pathlib import Path


def read_domains(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig") as stream:
        return [value for line in stream if (value := line.partition("#")[0].strip())]
