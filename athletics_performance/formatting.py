"""Small formatting and normalisation helpers shared by the club modules."""

from __future__ import annotations

import re


def normalize_label(text: str) -> str:
    """Return *text* lower-cased, without any whitespace, with ``’`` as ``'``.

    Used to compare event names written with different spacing or case.

    Examples
    --------
    >>> normalize_label("50m  Haies (65)")
    '50mhaies(65)'
    """
    return re.sub(r"[\s]+", "", text.strip().lower().replace("’", "'"))


def format_result(value: float, unit: str = "s") -> str:
    """Format a result the way SI-FFA writes it.

    Seconds become ``h'mm''cc`` (leading zero units are dropped), metres and
    other units become ``12m34``.

    Examples
    --------
    >>> format_result(11.5)
    "11''50"
    >>> format_result(62.34)
    "1'02''34"
    >>> format_result(4475.0)
    "1h14'35''"
    >>> format_result(7.45, "m")
    '7m45'
    """
    if unit != "s":
        return f"{value:.2f}".replace(".", "m")
    hours = int(value // 3600)
    minutes = int((value - 3600 * hours) // 60)
    sec = value - 3600 * hours - 60 * minutes
    whole = int(sec)
    cents = round((sec - whole) * 100)
    if cents == 100:
        whole += 1
        cents = 0
    if whole == 60:
        minutes += 1
        whole = 0
    if minutes == 60:
        hours += 1
        minutes = 0
    if hours:
        return f"{hours}h{minutes:02d}'{whole:02d}''" + (
            f"{cents:02d}" if cents else ""
        )
    if minutes:
        return f"{minutes}'{whole:02d}''{cents:02d}"
    return f"{whole}''{cents:02d}"


def date_fr_to_int(text: str) -> int:
    """Convert ``dd/mm/YYYY`` to the sortable integer ``YYYYMMDD``.

    Examples
    --------
    >>> date_fr_to_int("06/12/2026")
    20261206
    """
    return int(text[6:] + text[3:5] + text[:2])


def int_to_date_fr(value: int) -> str:
    """Convert ``YYYYMMDD`` to ``dd/mm/YYYY``.

    Examples
    --------
    >>> int_to_date_fr(20261206)
    '06/12/2026'
    """
    return f"{value % 100:02d}/{value // 100 % 100:02d}/{value // 10000}"
