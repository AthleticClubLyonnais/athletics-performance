"""Competition rules used when building club records and statistics."""

from __future__ import annotations

import datetime
import re

from .athlete import Athlete
from .performance import Performance

#: Youth and adult age categories, in increasing age order (masters excluded).
AGE_CATEGORIES = ("EA", "PO", "BE", "MI", "CA", "JU", "ES", "SE")

#: Masters categories M0 (35-39 years) to M7 (70-74 years).
MASTERS_CATEGORIES = tuple(f"M{i}" for i in range(8))

#: Maximum tail wind (m/s) for a performance to be eligible for a record.
MAX_LEGAL_WIND = 2.0

_WIND_SPRINT = re.compile(r"^(50m|60m|80m|100m|120m|200m)( haies.*)?$")
_WIND_HURDLES = re.compile(r"^(110m|100m|50m|60m|80m|200m) haies")


def masters_bracket(birth_year: int | str, on: datetime.date) -> int | None:
    """Return the masters bracket index (0 for M0 … 7 for M7) of an athlete.

    The age is the one reached during the athletics season containing *on*
    (see :meth:`Performance.season_of`).  Ages outside 35-74 return ``None``.

    Examples
    --------
    >>> masters_bracket(1982, datetime.date(2026, 12, 6))
    2
    >>> masters_bracket(2000, datetime.date(2026, 12, 6)) is None
    True
    """
    try:
        code = Athlete.category_code(int(birth_year), Performance.season_of(on))
    except (TypeError, ValueError):
        return None
    if code in MASTERS_CATEGORIES:
        return int(code[1:])
    return None


def siffa_masters_bracket(
    category: str, birth_year: int | str, on: datetime.date
) -> int | None:
    """Masters bracket of a SI-FFA line whose category denotes a master.

    SI-FFA writes masters as ``M0``-``M7`` or with older labels
    (``V1``-``V3``, ``VE``, ``MA``, ``M35``/``F40``...).  For any other
    category ``None`` is returned: the category is then used as exported.

    Examples
    --------
    >>> siffa_masters_bracket("V2", 1980, datetime.date(2026, 12, 6))
    2
    >>> siffa_masters_bracket("SE", 1995, datetime.date(2026, 12, 6)) is None
    True
    """
    if (
        re.fullmatch(r"M[0-7]", category)
        or category in ("V1", "V2", "V3", "VE", "MA")
        or re.fullmatch(r"[MF]\d\d", category)
    ):
        return masters_bracket(birth_year, on)
    return None


def is_wind_legal(event: str, indoor: bool, wind: str) -> bool:
    """Tell whether a wind reading allows a performance to count for records.

    Only outdoor sprints, hurdles, long jump and triple jump are wind-assisted
    events; a reading above ``+2.0 m/s`` makes the performance ineligible.
    A missing or unreadable reading is accepted.

    Parameters
    ----------
    event : str
        Event label (e.g. ``"100m"``, ``"Longueur"``, ``"110m Haies (106)"``).
    indoor : bool
        Whether the performance was set indoors.
    wind : str
        Wind reading as written in SI-FFA (e.g. ``"+1,2"``), may be empty.

    Examples
    --------
    >>> is_wind_legal("100m", False, "+2,5")
    False
    >>> is_wind_legal("100m", True, "+2,5")
    True
    >>> is_wind_legal("800m", False, "+4,0")
    True
    """
    name = event.lower()
    assisted = (not indoor) and (
        name in ("longueur", "triple saut")
        or _WIND_SPRINT.match(name)
        or _WIND_HURDLES.match(name)
    )
    if not assisted:
        return True
    if not wind:
        return True
    try:
        return float(wind.replace(",", ".")) <= MAX_LEGAL_WIND
    except ValueError:
        return True


#: Sex codes used by every object of the package: men, women, mixed (relays).
SEX_LABELS = {"M": "Homme", "F": "Femme", "X": "Mixte"}

_SEX_WORDS = {
    "m": "M", "h": "M", "homme": "M", "hommes": "M", "masculin": "M", "men": "M", "male": "M",
    "f": "F", "femme": "F", "femmes": "F", "feminin": "F", "féminin": "F", "w": "F", "women": "F", "female": "F",
    "x": "X", "mixte": "X", "mixed": "X",
}  # fmt: skip


def normalize_sex(value: object) -> str | None:
    """Return ``"M"``, ``"F"`` or ``"X"`` (mixed) for a sex written in any usual way.

    Examples
    --------
    >>> normalize_sex("Homme"), normalize_sex("f"), normalize_sex("Mixte")
    ('M', 'F', 'X')
    >>> normalize_sex("?") is None
    True
    """
    return _SEX_WORDS.get(str(value).strip().lower()) if value is not None else None
