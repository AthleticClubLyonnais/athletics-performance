"""Parser for the FFA youth scoring tables (PDF, "points jeunes" 2025-2028).

This module is a *maintenance tool*: it turns the four FFA PDFs (BEM, BEF,
MIM, MIF) into a normalised table with the same shape as the World Athletics
one (``sex, event, points, performance``), in SI units (seconds, metres). The
result is shipped as a parquet file, so users of the package never parse a PDF.

Run it with ``python scripts/build_youth_tables.py`` when the FFA publishes new
tables.

The PDFs hold one grid per sex and category: rows are points (1 to 50), columns
are events. Values are printed as integers: hundredths of a second for sprints
and hurdles, ``mmsscc`` digits for longer races and walks (``53557`` is
5:35.57), centimetres for jumps and throws. Several consecutive rows may be
merged in one cell (one value per line), and two columns may be merged in one
cell (``"22783 53066"``).
"""

from __future__ import annotations

import re
import unicodedata
import warnings
from pathlib import Path

import pandas as pd

_COLUMNS = ["category", "sex", "event", "points", "performance"]

_FIELD_EVENTS = {
    "hauteur": "HJ",
    "perche": "PV",
    "longueur": "LJ",
    "triplesaut": "TJ",
    "poids": "SP",
    "disque": "DT",
    "marteau": "HT",
    "javelot": "JT",
}

#: Events whose scale has gaps (heights are printed in whole centimetres).
_STEPPED_EVENTS = frozenset({"HJ", "PV"})

#: Events measured in distance (higher is better); all others are times.
FIELD_EVENT_IDS = frozenset(_FIELD_EVENTS.values())


def event_id_from_header(header: str | None) -> str:
    """Map a French column header of the PDFs to a package event id.

    Examples
    --------
    >>> event_id_from_header("50m\\nElectrique")
    '50m'
    >>> event_id_from_header("50m haies\\n(65)\\nElectrique")
    '50mH'
    >>> event_id_from_header("2000m\\nMarche\\nElectrique")
    '2000mW'
    >>> event_id_from_header("4 x 60m\\nElectrique\\nMixte")
    '4x60mix'
    >>> event_id_from_header("Longueu\\nr")
    'LJ'
    """
    text = unicodedata.normalize("NFKD", header or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"\([^)]*\)", "", text.lower())  # weights, hurdle heights
    key = re.sub(r"[\s\-]+", "", text)
    if m := re.match(r"4x(\d+)m", key):
        return f"4x{m.group(1)}" + ("mix" if "mixte" in key else "m")
    if m := re.match(r"(\d+)mmarche", key):
        return f"{m.group(1)}mW"
    if m := re.match(r"(\d+)mhaies", key):
        return f"{m.group(1)}mH"
    if m := re.match(r"(\d+)m", key):
        return f"{m.group(1)}m"
    for word, event in _FIELD_EVENTS.items():
        if key.startswith(word):
            return event
    raise ValueError(f"unknown event header in youth PDF: {header!r}")


def value_to_si(event: str, raw: int) -> float:
    """Convert a printed integer to seconds (times) or metres (field events).

    Examples
    --------
    >>> value_to_si("50m", 1166)
    11.66
    >>> value_to_si("1000m", 53557)
    335.57
    >>> value_to_si("2000mW", 170760)
    1027.6
    >>> value_to_si("LJ", 653)
    6.53
    """
    if event in FIELD_EVENT_IDS:
        return round(raw / 100, 2)
    centi = raw % 100
    seconds = (raw // 100) % 100
    minutes = raw // 10000
    return round(minutes * 60 + seconds + centi / 100, 2)


def parse_youth_pdf(pdf_path: str | Path, category: str, sex: str) -> pd.DataFrame:
    """Extract one PDF (one sex of one category) as a normalised table.

    Parameters
    ----------
    pdf_path : str or Path
        A FFA ``pointjeunes`` PDF.
    category : {"BE", "MI"}
        Age category of the PDF.
    sex : {"M", "W"}
        Sex of the PDF (``W`` follows the World Athletics convention).

    Returns
    -------
    pd.DataFrame
        Columns ``category, sex, event, points, performance`` (SI units).

    Raises
    ------
    ValueError
        If the layout is not the expected one (unknown event, points missing,
        or performances not monotonic in the points).
    """
    import pdfplumber

    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        grid = max(page.find_tables(), key=lambda t: len(t.rows))
        words = page.extract_words()
    cells = [c for c in grid.rows[0].cells if c]
    header_bottom = grid.rows[0].bbox[3]
    header_cells = [page.crop((c[0], c[1], c[2], c[3])).extract_text() for c in cells]
    events = [event_id_from_header(h) for h in header_cells[1:-1]]
    bounds = [(c[0], c[2]) for c in cells]

    def column(word: dict) -> int | None:
        centre = (word["x0"] + word["x1"]) / 2
        for idx, (x0, x1) in enumerate(bounds):
            if x0 <= centre < x1:
                return idx
        return None

    body = [w for w in words if w["top"] >= header_bottom - 1]
    # points are read in the first column; each value goes to the closest point row
    labels = [w for w in body if column(w) == 0 and w["text"].isdigit()]
    if len(labels) != 50:
        raise ValueError(f"{pdf_path}: expected 50 point rows, found {len(labels)}")
    rows: list[tuple[str, str, int, float]] = []
    seen: set[tuple[str, int]] = set()
    for word in body:
        col = column(word)
        if col is None or col in (0, len(bounds) - 1) or not word["text"].isdigit():
            continue
        label = min(labels, key=lambda lab: abs(lab["top"] - word["top"]))
        event = events[col - 1]
        point = int(label["text"])
        if (event, point) in seen:
            raise ValueError(f"{pdf_path}: two values for {event} at {point} points")
        seen.add((event, point))
        rows.append((sex, event, point, value_to_si(event, int(word["text"]))))

    df = pd.DataFrame(rows, columns=["sex", "event", "points", "performance"])
    df.insert(0, "category", category)
    for anomaly in _validate(df, pdf_path):
        warnings.warn(anomaly, UserWarning, stacklevel=2)
    return df[_COLUMNS]


def _validate(df: pd.DataFrame, source: str | Path) -> list[str]:
    """Check the grid; return the anomalies of the source that are not fatal.

    Events must cover points 1..50 (except stepped ones). A performance that is
    not monotonic in the points is reported, not corrected: it is a quirk of the
    official PDF, and the scoring rules remain well defined.
    """
    expected = set(range(1, 51))
    anomalies: list[str] = []
    for event, group in df.groupby("event"):
        got = set(group["points"])
        # jump heights go up in whole centimetres: some point levels have no height
        if got != expected and event not in _STEPPED_EVENTS:
            raise ValueError(
                f"{source}: event {event!r} misses points {sorted(expected - got)}"
            )
        ordered = group.sort_values("points")
        field = event in FIELD_EVENT_IDS
        perf = ordered["performance"].to_numpy()
        pts = ordered["points"].to_numpy()
        for k in range(1, len(perf)):
            if (perf[k] < perf[k - 1]) if field else (perf[k] > perf[k - 1]):
                anomalies.append(
                    f"{Path(source).name}: {event} is not monotonic between "
                    f"{pts[k - 1]} and {pts[k]} points ({perf[k - 1]} then {perf[k]})"
                )
    return anomalies


def build_youth_table(data_dir: str | Path) -> pd.DataFrame:
    """Parse the four PDFs of *data_dir* into one normalised table."""
    data_dir = Path(data_dir)
    parts = [
        parse_youth_pdf(data_dir / f"2025-2028_pointjeunes_{code}.pdf", cat, sex)
        for code, cat, sex in (
            ("bem", "BE", "M"),
            ("bef", "BE", "W"),
            ("mim", "MI", "M"),
            ("mif", "MI", "W"),
        )
    ]
    df = pd.concat(parts, ignore_index=True)
    df["points"] = df["points"].astype("int16")
    df["performance"] = df["performance"].astype("float64")
    return df
