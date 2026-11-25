"""Loading of experimental strain histories from CSV files.

Expected content: the first column is time in days, every further column is one measured
strain series (absolute strain, e.g. -3.2e-4).  The loader is tolerant to the usual
variants of such files:

* separator ``,``, ``;``, tab or whitespace (detected from the file),
* decimal comma (when the separator is not a comma), e.g. ``1,5;-0,00032``,
* optional header row (its column names become the series labels; without a header the
  file name is used),
* empty lines and lines starting with ``#`` are ignored; empty cells are skipped.
"""
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class ExperimentalSeries:
    """One measured strain history."""
    label: str
    source: str          # path of the CSV file
    t: np.ndarray        # time [days]
    strain: np.ndarray   # strain [-]


def _detect_separator(lines):
    sample = "\n".join(lines[:20])
    for sep in (";", "\t", ","):
        if sep in sample:
            return sep
    return None   # whitespace


def _to_float(cell, decimal_comma):
    cell = cell.strip().strip('"')
    if not cell:
        return np.nan
    if decimal_comma:
        cell = cell.replace(",", ".")
    return float(cell)


def load_csv(path):
    """Returns the list of ExperimentalSeries in a CSV file; raises ValueError if unreadable."""
    path = Path(path)
    lines = [ln for ln in path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
             if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise ValueError(f"{path.name}: no data")
    sep = _detect_separator(lines)
    decimal_comma = sep != ","
    rows = [ln.split(sep) if sep else ln.split() for ln in lines]

    header = None
    try:
        [_to_float(c, decimal_comma) for c in rows[0]]
    except ValueError:
        header = [c.strip().strip('"') for c in rows[0]]
        rows = rows[1:]

    data = []
    for n, row in enumerate(rows, start=2 if header else 1):
        try:
            data.append([_to_float(c, decimal_comma) for c in row])
        except ValueError:
            raise ValueError(f"{path.name}, data row {n}: not a number: {row}") from None
    ncol = max((len(r) for r in data), default=0)
    if ncol < 2:
        raise ValueError(f"{path.name}: at least two columns (time, strain) are needed")
    arr = np.full((len(data), ncol), np.nan)
    for i, r in enumerate(data):
        arr[i, :len(r)] = r

    series = []
    for j in range(1, ncol):
        ok = ~np.isnan(arr[:, 0]) & ~np.isnan(arr[:, j])
        if not ok.any():
            continue
        if header and j < len(header) and header[j]:
            label = header[j]
        else:
            label = path.stem if ncol == 2 else f"{path.stem} [{j}]"
        series.append(ExperimentalSeries(label, str(path), arr[ok, 0], arr[ok, j]))
    if not series:
        raise ValueError(f"{path.name}: no data")
    return series
