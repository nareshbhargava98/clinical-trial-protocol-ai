"""Minimal tabular helpers built on the standard-library ``csv`` module.

The toolkit deliberately avoids pandas so that it runs on numpy + scipy +
stdlib only. A table is represented as a list of ``dict[str, str]`` rows,
exactly as produced by :class:`csv.DictReader`.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable, Mapping, Sequence

import numpy as np

Row = dict[str, str]

TRUE_TOKENS = {"1", "true", "t", "yes", "y"}
FALSE_TOKENS = {"0", "false", "f", "no", "n"}


def read_csv(path: str | Path) -> list[Row]:
    """Read a CSV file into a list of row dictionaries (all values as str)."""
    with open(path, newline="", encoding="utf-8") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def write_csv(path: str | Path, rows: Sequence[Mapping[str, object]], fieldnames: Sequence[str] | None = None) -> None:
    """Write row dictionaries to CSV, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: _fmt(row.get(k, "")) for k in fieldnames})


def _fmt(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def is_missing(value: str | None) -> bool:
    """Return True for empty / NA-like cells."""
    return value is None or value.strip() == "" or value.strip().upper() in {"NA", "NAN", "NULL"}


def to_float(value: str | None) -> float:
    """Parse a cell as float; missing or unparsable values become ``nan``."""
    if is_missing(value):
        return float("nan")
    try:
        return float(value)  # type: ignore[arg-type]
    except ValueError:
        return float("nan")


def to_bool(value: str | None) -> bool | None:
    """Parse a cell as boolean; returns None if missing or unrecognised."""
    if is_missing(value):
        return None
    token = value.strip().lower()  # type: ignore[union-attr]
    if token in TRUE_TOKENS:
        return True
    if token in FALSE_TOKENS:
        return False
    return None


def column(rows: Iterable[Row], name: str) -> list[str]:
    """Extract a column as a list of raw strings."""
    return [row.get(name, "") for row in rows]


def numeric_matrix(rows: Sequence[Row], names: Sequence[str]) -> np.ndarray:
    """Build an ``(n_rows, n_columns)`` float matrix; booleans map to 0/1."""
    out = np.empty((len(rows), len(names)), dtype=float)
    for j, name in enumerate(names):
        for i, row in enumerate(rows):
            raw = row.get(name, "")
            as_bool = to_bool(raw)
            if as_bool is not None and not _looks_numeric(raw):
                out[i, j] = 1.0 if as_bool else 0.0
            else:
                out[i, j] = to_float(raw)
    return out


def _looks_numeric(raw: str) -> bool:
    try:
        float(raw)
        return True
    except (TypeError, ValueError):
        return False
