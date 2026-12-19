"""Read SI-FFA result exports and attach each line to a club event.

SI-FFA (the French federation's information system) exports a club's results
as a semicolon-separated CSV with 76 columns (an optional ``LICENCE`` column,
the club of origin, may follow).  This module

1. reads and validates a folder of such exports
   (:func:`read_siffa_exports`),
2. parses a SI-FFA performance text (:func:`parse_siffa_value`),
3. attaches every line to an event of a *reference list* of club events -
   typically the events of the club records workbook - and returns typed
   :class:`ClubResult` objects (:func:`build_club_results`).

Lines that cannot be attached (trail races, kids' athletics, free-distance
road races...) are not errors: they are counted and reported separately.
"""

from __future__ import annotations

import collections
import datetime
import glob
import os
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace

from .diagnostics import Diagnostics
from .formatting import normalize_label
from .performance import Performance

#: Column names of a SI-FFA "Ecran" export, in their usual order.  Columns are
#: found by *name* when reading, so a different order or extra columns are fine.
SIFFA_COLUMNS: tuple[str, ...] = (
    "N0_COMPET", "DATE_COMPET", "NOM_COMPET", "DEPART_COMPET", "VILLE_COMPET",
    "PAYS_COMPET", "NIVEAU_COMPET", "FAMILLE_COMPET", "TYPE_COMPET",
    "SOUSTYPE_COMPET", "SOUSSOUSTYPE_COMPET", "EPREUVE_LOGICA", "CODE_EPREUVE",
    "NOM_EPREUVE", "JOUR", "TOURNO", "SERIE", "NOM_SERIE", "PLACE",
    "PERF_FORMATEE", "PERF_NUM", "PERF_AJUS", "PERF_RELLE_AJUS",
    "PERF_RELLE_FORMATEE", "ESSAI", "QUALIFICATION", "TYPE_CHRONO", "NIVEAU",
    "POINT", "TYPE_VENT", "VENT", "NOM", "PRENOM", "NATIONALITE",
    "CATEG_ATHLETE", "SEXE_ATHLETE", "ANNEE_NAISSANCE", "NO_LICENCE", "NO_CLUB",
    "CLUB", "DEPT_ATHLETE", "LIGUE_ATHLETE", "POINT_EQUIPE", "CATEG_RELAIS",
    "DETAIL_RELAIS",
    *(f"{k}_{i}" for i in range(10) for k in ("EPREUVE", "PERF", "POINT")),
    "SCAT",
)  # fmt: skip

#: Number of standard columns of a SI-FFA "Ecran" export.
SIFFA_NCOL = len(SIFFA_COLUMNS)

#: Columns without which a performance cannot be managed: the file is rejected
#: when one of them is missing.
SIFFA_REQUIRED_COLUMNS = frozenset(
    {"DATE_COMPET", "NOM_EPREUVE", "PERF_FORMATEE", "NOM", "PRENOM"}
)

#: Columns that enrich a result (athlete identity, event family, wind...).
#: When one is missing the file is still read, with empty values, and a
#: warning is issued.
SIFFA_RECOMMENDED_COLUMNS = frozenset(
    {
        "NO_LICENCE",
        "SEXE_ATHLETE",
        "ANNEE_NAISSANCE",
        "CATEG_ATHLETE",
        "CODE_EPREUVE",
        "FAMILLE_COMPET",
        "VILLE_COMPET",
        "NOM_COMPET",
    }
)

#: Event labels of the French federation vocabulary (individual events and
#: relays; combined events are not attached).  Default reference list of
#: :func:`build_club_results` when a club has no records workbook.
STANDARD_EVENTS: tuple[str, ...] = (
    "1 000m",
    "1 000m Piste Courte",
    "1 500m",
    "1 500m Piste Courte",
    "1 Heure Marche",
    "1/2 Marathon",
    "10 000m",
    "10 000m Marche",
    "10 Km Marche Route",
    "10 Km Route",
    "100 Km Route",
    "100m",
    "100m Haies (76)",
    "100m Haies (84)",
    "120m",
    "15 Km Route",
    "2 000m",
    "2 000m Marche",
    "2 000m Marche Piste Courte",
    "20 Km Route",
    "2000m Steeple (76)",
    "200m",
    "200m Haies (76)",
    "200m Piste Courte",
    "24 Heures",
    "3 000m",
    "3 000m Marche",
    "3 000m Marche Piste Courte",
    "3000m Steeple (76)",
    "300m",
    "4 x 1 000m",
    "4 x 1 tour Piste Courte",
    "4 X 100m",
    "4 X 200m",
    "4 X 200m Piste Courte",
    "4 X 400m",
    "4 X 60m",
    "4 X 800m",
    "400m",
    "400m Haies (76)",
    "400m Piste Courte",
    "5 000m",
    "5 000m Marche",
    "5 Km Route",
    "50m",
    "50m - Salle",
    "50m Haies (65)",
    "50m Haies (65)-Salle",
    "50m Haies (76)",
    "50m Haies (76)-Salle",
    "50m Haies (84)-Salle",
    "60m - Salle",
    "60m Haies (76)-Salle",
    "60m Haies (84)-Salle",
    "800m",
    "800m Piste Courte",
    "800m-200m-200m-800m",
    "800m-200m-200m-800m (Mixte)",
    "80m",
    "80m Haies (76)",
    "Disque (0.6 kg)",
    "Disque (0.8 kg)",
    "Disque (1.0 kg)",
    "Ekiden",
    "Hauteur",
    "Hauteur - Salle",
    "Heure Piste",
    "Javelot (400 g)",
    "Javelot (500 g)",
    "Javelot (600 g)",
    "Longueur",
    "Longueur - Salle",
    "Marathon",
    "Marteau (2 kg)",
    "Marteau (3 kg)",
    "Marteau (4 kg)",
    "Perche",
    "Perche - Salle",
    "Poids (2 kg)",
    "Poids (2 kg) - Salle",
    "Poids (3 kg)",
    "Poids (3 kg) - Salle",
    "Poids (4 kg)",
    "Poids (4 kg) - Salle",
    "Relais Medley Sprint (100-200-300-400)",
    "Triple saut",
    "Triple saut - Salle",
    "110m haies (106)",
    "110m Haies (91)",
    "110m Haies (99)",
    "20 Km Marche Route",
    "2000m Steeple (84)",
    "3 000m Piste Courte",
    "3000m Steeple (91)",
    "400m Haies (84)",
    "400m Haies (91)",
    "5 000m Marche-Salle",
    "60m Haies (106)-Salle",
    "60m Haies (91)-Salle",
    "60m Haies (99)-Salle",
    "80m Haies (84)",
    "Disque (1.2 kg)",
    "Disque (1.5 kg)",
    "Disque (1.75 kg)",
    "Disque (2.0 kg)",
    "Javelot (700 g)",
    "Javelot (800 g)",
    "Marteau (5 kg)",
    "Marteau (6 kg)",
    "Marteau (7.26 kg)",
    "Poids (5 kg)",
    "Poids (5 kg) - Salle",
    "Poids (6 kg)",
    "Poids (6 kg) - Salle",
    "Poids (7 kg) - Salle",
    "Poids (7.26 kg)",
    "4 X 200m mixte",
    "4 x 60m mixte",
)

#: Optional column added by the club (the athlete's section of origin).
SIFFA_OPTIONAL_COLUMNS = frozenset({"LICENCE"})

# Positions of the raw columns used below (index in :data:`SIFFA_COLUMNS`) and of
# the two columns appended by read_siffa_exports.
_DATE, _COMP, _CITY, _FAMILY, _CODE, _NAME = 1, 2, 4, 7, 12, 13
_PERF, _ADJ, _REAL, _TIMING, _LEVEL, _POINTS = 19, 21, 23, 26, 27, 28
_WINDTYPE, _WIND, _LAST, _FIRST = 29, 30, 31, 32
_CATEG, _SEX, _BIRTH, _LICENCE, _CLUB = 34, 35, 36, 37, 39
_RELAYCAT, _RELAYDETAIL = 43, 44
_SOURCE, _ORIGIN = 76, 77
_NO_CLUB = 38


@dataclass(frozen=True)
class ClubSections:
    """How to deduce the section (sub-club) of a line from its club number and label.

    Some clubs are made of several sections that each have their own FFA club
    number, while their athletes' lines may carry the number of the parent club
    (and a label cut at a fixed length).  A :class:`ClubSections` describes the
    clues of *your* club.  By default it is empty, and no section is deduced:
    the origin of a line is then only what the optional ``LICENCE`` column of the
    export says.

    Parameters
    ----------
    numbers : mapping of str to str
        FFA club number (6 digits) -> section.  The number of the parent club,
        shared by every section, tells nothing and must not be listed.
    label_words : tuple of (str, str)
        ``(word, section)`` pairs searched, in order and ignoring case, in the
        club label of the line.  They are tried **before** the numbers, because
        a section's athletes often carry the parent club number.

    Examples
    --------
    >>> sections = ClubSections(
    ...     numbers={"075902": "NORD"},
    ...     label_words=(("OUEST", "OUEST"),),
    ... )
    >>> sections.section_of("075902", "")
    'NORD'
    >>> sections.section_of("75901", "Ace - S/l Athletic Club Ouest")
    'OUEST'
    >>> sections.section_of("75901", "Ace - S/l  Athletic Clu")
    ''
    """

    numbers: Mapping[str, str] = field(default_factory=dict)
    label_words: tuple[tuple[str, str], ...] = ()

    def section_of(self, number: str, label: str) -> str:
        """Section deduced from a club *number* and *label* (``""`` if unknown)."""
        text = label.upper()
        for word, section in self.label_words:
            if word.upper() in text:
                return section
        digits = number.strip().replace("\xa0", "")
        return self.numbers.get(digits.zfill(6), "") if digits else ""


def section_of_club(
    number: str, label: str, sections: ClubSections | None = None
) -> str:
    """Section deduced from a line's club number and label.

    Parameters
    ----------
    number, label : str
        ``NO_CLUB`` and ``CLUB`` columns of the line.
    sections : ClubSections, optional
        The clues of the club.  Without them nothing can be deduced.

    Examples
    --------
    >>> section_of_club("075902", "")
    ''
    >>> section_of_club("075902", "", ClubSections(numbers={"075902": "NORD"}))
    'NORD'
    """
    return sections.section_of(number, label) if sections else ""


_DATE_RX = re.compile(r"\d\d/\d\d/\d{4}")


def _day_number(date: str) -> int:
    d, m, y = date.strip().split("/")
    return int(y) * 372 + int(m) * 31 + int(d)


def fill_missing_origins(rows: list[list[str]]) -> int:
    """Fill the empty club of origin of *rows* from the same licence.

    In recent exports the club label is cut at a fixed length and carries the
    number of the parent club, so the section of a line cannot always be read
    from the line itself.  The licence number is stable though: a line without
    origin takes the origin of the **nearest in time** line of the same licence
    that has one.  A licence with no known origin stays empty.

    Parameters
    ----------
    rows : list of list of str
        Rows returned by :func:`read_siffa_exports` (modified in place).

    Returns
    -------
    int
        Number of lines filled.

    Examples
    --------
    >>> a = [""] * 78; a[1] = "01/01/2018"; a[37] = "7"; a[77] = "NORD"
    >>> b = [""] * 78; b[1] = "01/01/2024"; b[37] = "7"
    >>> fill_missing_origins([a, b]), b[77]
    (1, 'NORD')
    """
    known: dict[str, list[tuple[int, str]]] = {}
    for r in rows:
        if r[_ORIGIN] and r[_LICENCE].strip():
            known.setdefault(r[_LICENCE].strip(), []).append(
                (_day_number(r[_DATE]), r[_ORIGIN])
            )
    filled = 0
    for r in rows:
        lic = r[_LICENCE].strip()
        if r[_ORIGIN] or lic not in known:
            continue
        day = _day_number(r[_DATE])
        r[_ORIGIN] = min(known[lic], key=lambda x: abs(x[0] - day))[1]
        filled += 1
    return filled


def parse_siffa_value(text: str) -> tuple[float | None, str]:
    """Parse a SI-FFA performance text into ``(value, unit)``.

    Times become seconds (unit ``"s"``), distances metres (``"m"``) and
    combined-event totals points (``"pts"``).  Unreadable texts return
    ``(None, "")``.

    Examples
    --------
    >>> parse_siffa_value("11''50")
    (11.5, 's')
    >>> parse_siffa_value("1'02''34")
    (62.34, 's')
    >>> parse_siffa_value("1h14'35''")
    (4475, 's')
    >>> parse_siffa_value("7m45")
    (7.45, 'm')
    >>> parse_siffa_value("4 539 pts")
    (4539.0, 'pts')
    >>> parse_siffa_value("abc")
    (None, '')
    """
    s = text.strip()
    if not s:
        return None, ""
    m = re.fullmatch(r"([\d ]+)\s*pts", s)
    if m:
        return float(m.group(1).replace(" ", "")), "pts"
    m = re.fullmatch(r"(\d+)km(\d+)m", s)
    if m:
        return float(int(m.group(1)) * 1000 + int(m.group(2))), "m"
    m = re.fullmatch(r"([\d ]+)\s*m", s)
    if m and " " in s.strip():
        return float(m.group(1).replace(" ", "")), "m"
    m = re.fullmatch(r"(\d+)m(\d+)", s)
    if m:
        return float(f"{m.group(1)}.{m.group(2)}"), "m"
    m = re.fullmatch(r"(\d+)h(\d+)'(\d+)(?:''(\d+)?)?", s)
    if m:
        h, mi, sec, cs = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
        return round(h * 3600 + mi * 60 + sec + (float("0." + cs) if cs else 0), 2), "s"
    m = re.fullmatch(r"h(\d+)'(\d+)''(\d+)?", s)
    if m:
        mi, sec, cs = int(m.group(1)), int(m.group(2)), m.group(3)
        return round(mi * 60 + sec + (float("0." + cs) if cs else 0), 2), "s"
    m = re.fullmatch(r"(\d+)'(\d+)''(\d+)?", s)
    if m:
        mi, sec, cs = int(m.group(1)), int(m.group(2)), m.group(3)
        return round(mi * 60 + sec + (float("0." + cs) if cs else 0), 2), "s"
    m = re.fullmatch(r"'(\d+)''(\d+)", s)
    if m:
        return round(int(m.group(1)) + float("0." + m.group(2)), 2), "s"
    m = re.fullmatch(r"(\d+)''(\d+)", s)
    if m:
        return round(float(f"{m.group(1)}.{m.group(2)}"), 2), "s"
    return None, ""


@dataclass(frozen=True)
class ClubResult:
    """One individual or relay result of a club athlete, attached to a club event.

    Parameters
    ----------
    event : str
        Club event label (as written in the records workbook).
    indoor : bool
        ``True`` for an indoor performance.
    sex : {"M", "F"} or None
        Athlete sex (``None`` for unreadable values and some relays).
    category : str
        SI-FFA category of the athlete (``"SE"``, ``"M2"``, ``"VEM"``...).
    birth_year : str
        Year of birth as exported (may be empty).
    value : float
        Result in the event unit: seconds, metres or points.  For track
        events this is the electronic time adjusted to the hundredth.
    value_raw : float
        Result of the formatted ``PERF_FORMATEE`` column (before adjustment).
    perf_text, perf_text_raw : str
        Result as written in SI-FFA (real time / formatted time).
    date : datetime.date
        Date of the competition.
    city, competition : str
        Place and (truncated) competition name.
    last_name, first_name, licence : str
        Athlete identity; *licence* may be empty.
    wind, wind_type : str
        Wind reading and its type.
    timing : str
        Timing type (``"E"`` electronic, ``"M"`` manual...).
    event_code, family : str
        SI-FFA event code and competition family (``"PI"``, ``"SA"``, ``"HS"``...).
    source : str
        Name of the export file the line comes from.
    club_label : str
        Club label of the line (truncated to 25 characters).
    origin_club : str
        Section (sub-club) the athlete belongs to, as written in the optional
        ``LICENCE`` column or deduced with a :class:`ClubSections`; ``""`` when
        unknown.
    is_relay : bool
        ``True`` for a relay line.
    relay_category, relay_detail : str
        Team category and composition of a relay.
    points : str
        POINT column (scoring table points), may be empty.
    level : str
        Performance level (``"R3"``, ``"N2"``...), may be empty.
    category_override : str
        Category forced by a manual entry (empty otherwise).
    """

    event: str
    indoor: bool
    sex: str | None
    category: str
    birth_year: str
    value: float
    value_raw: float
    perf_text: str
    perf_text_raw: str
    date: datetime.date
    city: str
    competition: str
    last_name: str
    first_name: str
    licence: str
    wind: str = ""
    wind_type: str = ""
    timing: str = ""
    event_code: str = ""
    family: str = ""
    source: str = ""
    club_label: str = ""
    origin_club: str = ""
    is_relay: bool = False
    relay_category: str = ""
    relay_detail: str = ""
    points: str = ""
    level: str = ""
    category_override: str = ""

    @property
    def date_int(self) -> int:
        """Date as the sortable integer ``YYYYMMDD``."""
        return self.date.year * 10000 + self.date.month * 100 + self.date.day

    @property
    def date_fr(self) -> str:
        """Date as ``dd/mm/YYYY``."""
        return self.date.strftime("%d/%m/%Y")

    @property
    def athlete_key(self) -> str:
        """Licence when known, else the concatenated names."""
        return self.licence or (self.last_name + self.first_name)

    def with_category(self, category: str) -> ClubResult:
        """Return a copy whose category is forced to *category*."""
        return replace(self, category_override=category)

    @property
    def unit(self) -> str:
        """Unit of :attr:`value` read from the result text: ``"s"``, ``"m"`` or ``"pts"``."""
        return parse_siffa_value(self.perf_text)[1]

    def to_performance(self, event_id: str | None = None) -> Performance:
        """Convert to a :class:`Performance` (times and distances only).

        Parameters
        ----------
        event_id : str, optional
            Event identifier to store; defaults to the club event label.

        Raises
        ------
        ValueError
            For combined-event totals (points), which :class:`Performance`
            does not model.
        """
        unit = self.unit
        if unit not in ("s", "m"):
            raise ValueError(
                "only times and distances can be converted to a Performance"
            )
        return Performance(
            perf_id=f"{self.source}:{self.athlete_key}:{self.date_int}:{self.event}:{self.perf_text}",
            date=self.date,
            result_value=self.value,
            measurement="distance" if unit == "m" else "time",
            unit=unit,
            athlete_id=self.licence,
            event_id=event_id or self.event,
            venue=self.city,
            club_id_snapshot=self.origin_club or None,
            category_snapshot=self.category_override or self.category,
        )


@dataclass
class ClubHistory:
    """Outcome of :func:`build_club_results`.

    Attributes
    ----------
    results : list of ClubResult
        Lines attached to a reference event, duplicates removed.
    unrecognized : collections.Counter
        Event names (individual lines) that match no reference event.
    unrecognized_relays : collections.Counter
        Same for relay lines.
    duplicates_removed : int
        Number of lines dropped because the same result appears in two files.
    """

    results: list[ClubResult]
    unrecognized: collections.Counter
    unrecognized_relays: collections.Counter
    duplicates_removed: int = 0


def read_siffa_exports(
    folder: str,
    diagnostics: Diagnostics | None = None,
    sections: ClubSections | None = None,
) -> list[list[str]]:
    """Read every ``*.csv`` SI-FFA export of *folder* into raw rows.

    Columns are found by **name**, so their order does not matter and unknown
    columns are ignored.  The columns of :data:`SIFFA_REQUIRED_COLUMNS` (date,
    event, result, athlete name) must be present, otherwise the file is
    rejected with an error; a missing column of
    :data:`SIFFA_RECOMMENDED_COLUMNS` only triggers a warning and gives empty
    values.  A stray ``;`` inside the ``ESSAI`` column is repaired.  Each
    returned row is laid out like the standard export (:data:`SIFFA_COLUMNS`,
    76 values) followed by the source file name and the *origin* of the athlete
    (a section of the club): the value of the optional ``LICENCE`` column or,
    when it is absent or empty, the section deduced from the club number and
    label with *sections*, else ``""``.

    Parameters
    ----------
    folder : str
        Directory containing the exports.
    diagnostics : Diagnostics, optional
        Receives warnings and errors (a silent one is created if omitted).
    sections : ClubSections, optional
        Clues to deduce the section of the lines that have no origin.

    Returns
    -------
    list of list of str
        Raw rows, in file-name order.
    """
    diag = diagnostics or Diagnostics(echo=False)
    files = sorted(glob.glob(os.path.join(folder, "*.csv")))
    if not files:
        diag.error(f"aucun CSV trouvé dans {folder}")
        return []
    rows: list[list[str]] = []
    for f in files:
        src = os.path.basename(f)[:-4]
        with open(f, "rb") as fh:
            raw = fh.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
        lines = [ln for ln in re.split(r"\r?\n", text) if ln.strip()]
        if not lines:
            diag.warn(f"{src} : fichier vide")
            continue
        header = [x.strip() for x in lines[0].lstrip("﻿").split(";")]
        hidx: dict[str, int] = {}
        for j, name in enumerate(header):
            hidx.setdefault(name, j)
        absent = sorted(SIFFA_REQUIRED_COLUMNS - hidx.keys())
        if absent:
            diag.error(
                f"{src} : colonnes obligatoires absentes : {', '.join(absent)} "
                f"({len(header)} colonnes trouvées ; format d'export modifié ?)"
            )
            continue
        weak = sorted(SIFFA_RECOMMENDED_COLUMNS - hidx.keys())
        if weak:
            diag.warn(f"{src} : colonnes absentes (valeurs vides) : {', '.join(weak)}")
        ncols = len(header)
        essai = hidx.get("ESSAI")
        origin_at = hidx.get("LICENCE")
        # canonical position -> position in this file
        pick = [(i, hidx[n]) for i, n in enumerate(SIFFA_COLUMNS) if n in hidx]
        bad = good = 0
        for line in lines[1:]:
            r = line.split(";")
            k = len(r) - ncols
            if k > 0 and essai is not None:  # stray ";" in ESSAI
                r = (
                    r[:essai]
                    + [" , ".join(r[essai : essai + 1 + k])]
                    + r[essai + 1 + k :]
                )
            if len(r) != ncols:
                bad += 1
                continue
            row = [""] * SIFFA_NCOL
            for i, j in pick:
                row[i] = r[j]
            if not _DATE_RX.fullmatch(row[_DATE].strip()):
                continue
            row.append(src)
            origin = r[origin_at].strip().upper() if origin_at is not None else ""
            row.append(origin or section_of_club(row[_NO_CLUB], row[_CLUB], sections))
            rows.append(row)
            good += 1
        diag.info(
            f"  {src:10s} {good:6d} lignes"
            + (f"  ({bad} ligne(s) mal formée(s) ignorée(s))" if bad else "")
        )
        if bad > max(5, 0.01 * (good + bad)):
            diag.error(f"{src} : {bad} lignes mal formées sur {good + bad}")
    fill_missing_origins(rows)
    return rows


# ───────────────────────── attachment to club events ─────────────────────────
_EXCLUDED = re.compile(
    r"deca |d[ée]cathlon|heptathlon|octathlon|penta|triathlon|tri'athlon|tetra|kid|jeunes juges|pouss|medecine|balles|vortex|slalom|navette|formule|endurance|saut en croix|lancer|echelle|sprint|bond",
    re.IGNORECASE,
)
_COMBINED = re.compile(
    r"deca |d[ée]cathlon|heptathlon|octathlon|penta|tetra|triathlon|tri'athlon|pouss'athlon",
    re.IGNORECASE,
)
_ROAD_NAMES = {
    "5 Km Route",
    "10 Km Route",
    "15 Km Route",
    "20 Km Route",
    "1/2 Marathon",
    "Marathon",
    "100 Km Route",
    "24 Heures",
    "Heure Piste",
    "Ekiden",
    "10 Km Marche Route",
    "20 Km Marche Route",
}
_ALIASES = {
    "triple-salle": "Triple saut - Salle",
    "poids(7kg)": "Poids (7.26 kg)",
    "marteau(7kg)": "Marteau (7.26 kg)",
    "disque(1.7kg)": "Disque (1.75 kg)",
    "100m-200m-300m-400m": "Relais Medley Sprint (100-200-300-400)",
}
_NOT_ROAD_CODES = {"003", "3", "015", "005", "016", "032", "033", "298", "286", "296"}


def _event_name(row: list[str]) -> str:
    """Event name of a raw row, without category suffix or ``/F1`` markers."""
    name = row[_NAME].strip().split(" / ")[0].strip()
    name = re.sub(r"\s*/F\d+$", "", name)
    return re.sub(r"\s+(BE|MI|CA|JU|ES|SE|MA|EA|PO)$", "", name)


class _EventMatcher:
    """Find the reference event of a raw SI-FFA row (individual or relay)."""

    def __init__(self, rows: list[list[str]], reference_events: Iterable[str]) -> None:
        self.rev = {normalize_label(e): e for e in reference_events}
        rc: dict[str, collections.Counter] = collections.defaultdict(
            collections.Counter
        )
        for r in rows:
            n = r[_NAME].split(" / ")[0].strip()
            if r[_FAMILY] in ("HS", "MA", "PI") and n in _ROAD_NAMES:
                rc[r[_CODE].strip()][n] += 1
        self.road_code = {
            c: v.most_common(1)[0][0] for c, v in rc.items() if c not in _NOT_ROAD_CODES
        }
        cm: dict[tuple, collections.Counter] = collections.defaultdict(
            collections.Counter
        )
        for r in rows:
            if r[_FAMILY] in ("PI", "SA") and not _COMBINED.search(r[_NAME]):
                e = self.rev.get(normalize_label(_event_name(r)))
                if e:
                    cm[(r[_CODE].strip(), r[_FAMILY])][e] += 1
        self.code_map = {k: v.most_common(1)[0][0] for k, v in cm.items()}
        self.code_map[("952", "SA")] = "2 000m Marche Piste Courte"
        self.code_map[("953", "SA")] = "3 000m Marche Piste Courte"

    def _plain_event(self, r: list[str]) -> tuple[str | None, bool]:
        rev = self.rev
        m = re.match(
            r"^(Perche|Longueur|Hauteur) - Salle\s*-\s*[\w ]{1,6}$",
            _event_name(r).strip(),
        )
        if m and rev.get(normalize_label(m.group(1) + " - Salle")):
            return rev[normalize_label(m.group(1) + " - Salle")], True
        fam = r[_FAMILY]
        code = r[_CODE].strip()
        nm = _event_name(r)
        n = normalize_label(nm)
        if _EXCLUDED.search(nm) or fam == "CR":
            return None, False
        indoor = (fam == "SA") or "salle" in n or "pistecourte" in n
        if code in self.road_code and fam in ("HS", "MA"):
            return self.road_code[code], False
        if n in rev:
            ev = rev[n]
        elif n in _ALIASES:
            ev = _ALIASES[n]
        else:
            m = re.match(r"^(.*?)-salle$", n)
            ev = None
            if m:
                b = m.group(1)
                if b + "pistecourte" in rev:
                    ev = rev[b + "pistecourte"]
                if ev is None and n in rev:
                    ev = rev[n]
                if ev is None:
                    kk = (
                        normalize_label(
                            nm.replace("-salle", "").replace("- Salle", "").strip()
                        )
                        + "-salle"
                    )
                    if kk in rev:
                        ev = rev[kk]
            if ev is None:
                for evn in sorted(rev, key=len, reverse=True):
                    if n.startswith(evn) and len(n) > len(evn):
                        rest = nm.replace(" ", "").lower()[len(evn) :]
                        if (
                            rest
                            and not re.search(
                                r"haies|marche|steeple|piste|salle|[0-9(-]",
                                rest.replace("n2", ""),
                            )
                            and re.fullmatch(r"(n2|[a-zé\.]+)+", rest)
                        ):
                            ev = rev[evn]
                            break
            if ev is None and len(n) >= 14:
                pm = [rev[k] for k in rev if k.startswith(n)]
                if len(pm) == 1:
                    ev = pm[0]
            if ev is None:
                return None, indoor
        return ev, indoor

    def _combined_total(self, r: list[str]) -> tuple[str, bool] | None:
        """Total points of a combined event ("4 539 pts") -> its club event."""
        if not re.search(r"\d\s*pts$", r[_PERF].strip()) or r[_FAMILY] not in (
            "PI",
            "SA",
        ):
            return None
        n = unicodedata.normalize("NFD", r[_NAME].strip().lower())
        n = "".join(c for c in n if not unicodedata.combining(c))
        indoor = r[_FAMILY] == "SA" or "salle" in n
        if n.startswith("deca"):
            ev = "Decathlon"
        elif n.startswith("octa"):
            ev = "Octathlon"
        elif n.startswith("hepta"):
            ev = "Heptathlon - Salle" if indoor else "Heptathlon"
        elif n.startswith("penta") and indoor:
            ev = (
                "Pentathlon Lg- Salle"
                if re.search(r"\blg\b", n)
                else "Pentathlon Pch- Salle"
                if re.search(r"\bpch\b", n)
                else "Pentathlon - salle"
            )
        elif n.startswith("triathlon") and not re.search(r"\bpb\b", n):
            ev = "Triathlon - salle" if indoor else "Triathlon"
        else:
            return None
        found = self.rev.get(normalize_label(ev))
        return (found, indoor) if found else None

    def match(self, r: list[str]) -> tuple[str | None, bool]:
        """Return ``(event, indoor)`` of a raw row; ``event`` is ``None`` if unknown."""
        total = self._combined_total(r)
        if total:
            return total
        if _COMBINED.search(r[_NAME]) and r[_FAMILY] in ("PI", "SA"):
            indoor = (r[_FAMILY] == "SA") or ("salle" in r[_NAME].lower())
            ev = self.code_map.get((r[_CODE].strip(), "SA" if indoor else r[_FAMILY]))
            if ev and not re.search(r"kid|jeunes", r[_NAME], re.IGNORECASE):
                return ev, indoor
            return None, False
        return self._plain_event(r)


def build_club_results(
    rows: list[list[str]],
    reference_events: Iterable[str] | None = None,
    diagnostics: Diagnostics | None = None,
) -> ClubHistory:
    """Attach raw SI-FFA rows to the events of a reference list.

    Duplicated lines (same competition, athlete, event, result and heat seen
    in two club exports) are removed.  Lines of free-distance road races,
    kids' athletics, cross-country and trails are not part of the reference
    list and are reported in :attr:`ClubHistory.unrecognized`.

    Parameters
    ----------
    rows : list of list of str
        Raw rows from :func:`read_siffa_exports`.
    reference_events : iterable of str, optional
        Event labels to attach to (e.g. those of the club records workbook).
        Defaults to :data:`STANDARD_EVENTS`.
    diagnostics : Diagnostics, optional
        Receives an information line for removed duplicates.

    Returns
    -------
    ClubHistory
    """
    diag = diagnostics or Diagnostics(echo=False)
    if reference_events is None:
        reference_events = STANDARD_EVENTS
    seen: set = set()
    dedup: list[list[str]] = []
    for r in rows:
        k = (
            r[1],
            r[0],
            r[12],
            r[37],
            r[31],
            r[32],
            r[19],
            r[18],
            r[16],
            r[15],
            r[13][:20],
        )
        if k in seen:
            continue
        seen.add(k)
        dedup.append(r)
    removed = len(rows) - len(dedup)
    if removed:
        diag.info(
            "     doublons entre fichiers (même compétition, athlète, épreuve, performance, série) : "
            f"{removed} ligne(s) retirée(s)"
        )
    matcher = _EventMatcher(dedup, reference_events)
    results: list[ClubResult] = []
    unrecognized: collections.Counter = collections.Counter()
    unrecognized_relays: collections.Counter = collections.Counter()
    for r in dedup:
        ev, indoor = matcher.match(r)
        if not ev:
            nm = _event_name(r)
            if r[_RELAYDETAIL].strip():
                unrecognized_relays[nm] += 1
                continue
            if (
                r[_FAMILY] not in ("CR",)
                and not _EXCLUDED.search(r[_NAME])
                and not re.fullmatch(r"\d+([.,]\d+)?\s?km", nm.lower())
            ):
                unrecognized[nm] += 1  # free road distances are ignored
            continue
        text = r[_REAL].strip() or r[_PERF].strip()
        text_raw = r[_PERF].strip()
        v = parse_siffa_value(text)
        vo = parse_siffa_value(text_raw)
        if text.startswith("'") or not v or v[0] is None:
            continue
        val = v[0]
        val_raw = vo[0] if vo and vo[0] is not None else val
        if (
            v[1] == "s"
            and r[_FAMILY] in ("PI", "SA")
            and not re.search(r"route|marathon|heure|24 h", ev, re.IGNORECASE)
        ):
            try:
                a = int(r[_ADJ])
            except ValueError:
                a = None
            if a is not None and 0 < a < 99999999:
                val = (a // 10000) * 60 + (a // 100) % 100 + (a % 100) / 100
        d = r[_DATE].strip()
        results.append(
            ClubResult(
                event=ev,
                indoor=indoor,
                sex=r[_SEX] if r[_SEX] in ("M", "F") else None,
                category=r[_CATEG].strip().upper(),
                birth_year=r[_BIRTH],
                value=val,
                value_raw=val_raw,
                perf_text=text,
                perf_text_raw=text_raw,
                date=datetime.date(int(d[6:]), int(d[3:5]), int(d[:2])),
                city=r[_CITY],
                competition=r[_COMP][:40],
                last_name=r[_LAST].strip(),
                first_name=r[_FIRST].strip(),
                licence=r[_LICENCE].strip(),
                wind=r[_WIND].strip(),
                wind_type=r[_WINDTYPE].strip(),
                timing=r[_TIMING],
                event_code=r[_CODE].strip(),
                family=r[_FAMILY],
                source=r[_SOURCE],
                club_label=r[_CLUB][:25],
                origin_club=(r[_ORIGIN] if len(r) > _ORIGIN else "").strip().upper(),
                is_relay=bool(r[_RELAYDETAIL].strip()),
                relay_category=r[43].strip(),
                relay_detail=r[_RELAYDETAIL].strip(),
                points=r[_POINTS].strip(),
                level=r[_LEVEL].strip().upper(),
            )
        )
    return ClubHistory(results, unrecognized, unrecognized_relays, removed)
