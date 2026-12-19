"""Cross-country, road races and trails: results outside the records workbook.

:func:`~athletics_performance.siffa.build_club_results` attaches the lines of a
SI-FFA export to the events of the club records workbook (track, field and the
standard road races).  Everything else - cross-country, trail races and road
races of a free distance - used to be ignored.  This module turns those lines
into typed :class:`OutdoorResult` objects, from the **same raw rows** (so the
same duplicate removal applies) and flags the *highlights* of each result:
podium, top 10, best place of the athlete on a recurring course, personal best
on a course.

Cross-country has no comparable performance (the course changes from one
edition to the next), so it is ranked by **place**; road races and trails keep
their time and, when the distance is readable, their pace.
"""

from __future__ import annotations

import collections
import datetime
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field

from .diagnostics import Diagnostics
from .siffa import (
    _CATEG,
    _COMP,
    _DATE,
    _FAMILY,
    _FIRST,
    _LAST,
    _LICENCE,
    _ORIGIN,
    _BIRTH,
    _PERF,
    _REAL,
    _RELAYDETAIL,
    _SEX,
    _SOURCE,
    ClubResult,
    _event_name,
    parse_siffa_value,
)

#: Flag bits of :attr:`OutdoorResult.flags`.
PODIUM = 1  #: place 1 to 3 in the race ("TOP 3").
TOP10 = 2  #: place 4 to 10 in the race ("TOP 10").
BEST_PLACE = 4  #: best place of the athlete on this course (at least the 2nd time).
BEST_TIME = 8  #: personal best ("PB"): road race over a standard distance only.
IN_RECORDS = 16  #: also attached to an event of the records workbook.
TOP25 = 32  #: place 11 to 25 in the race ("TOP 25").
BEST_COURSE = (
    64  #: fastest time of the athlete on this course and distance (road, trail).
)

#: Trail / ultra races, recognised from the competition or event name.
TRAIL_RX = re.compile(r"trail|ttn|templiers|saintelyon|saint[ée]lyon|ut4m|ultra", re.I)

#: Columns of the raw rows that are not exported by :mod:`~athletics_performance.siffa`.
_PLACE = 18
_LEVEL_COMP = 6

_NOT_OUTDOOR = re.compile(r"marche|relais|ekiden|nordique|vtt|duathlon|biathlon", re.I)
_KM = re.compile(r"(\d+(?:[.,]\d+)?)\s*km", re.I)
_YEAR = re.compile(r"\b(19|20)\d{2}\b")
_EDITION = re.compile(
    r"\b\d+\s*(?:e|ème|eme|er|ere|ère|è)\b(?:\s*[eé]dition)?|\b[eé]dition\b|\b\d+\s*[eé]d\.?",
    re.I,
)
_MIN_PACE, _MAX_PACE = 2.7, 15.0  # minutes per km: outside this the time is not trusted
_SEMI_KM, _MARATHON_KM = 21.0975, 42.195
#: A "best place" is only a highlight when it is in the first places of the race.
BEST_PLACE_MAX = 25

#: Standard road distances (label, minimum km, maximum km) for personal bests.
ROAD_STANDARDS: tuple[tuple[str, float, float], ...] = (
    ("5 km", 4.8, 5.3),
    ("10 km", 9.5, 10.5),
    ("Semi", 20.5, 21.6),
    ("Marathon", 41.5, 43.0),
)


def standard_road_distance(km: float | None) -> str | None:
    """Label of the standard road distance matching *km*, or ``None``.

    Examples
    --------
    >>> standard_road_distance(10.0), standard_road_distance(21.1)
    ('10 km', 'Semi')
    >>> standard_road_distance(7.0) is None
    True
    """
    if km is None:
        return None
    for label, low, high in ROAD_STANDARDS:
        if low <= km <= high:
            return label
    return None


def discipline_of(family: str, competition: str, event: str) -> str | None:
    """Discipline of a SI-FFA line: ``"cross"``, ``"route"``, ``"trail"`` or ``None``.

    Parameters
    ----------
    family : str
        ``FAMILLE_COMPET`` (``"CR"`` cross-country, ``"HS"`` off-stadium...).
    competition, event : str
        Competition and event names.

    Returns
    -------
    str or None
        ``None`` for track, field and indoor lines, and for the off-stadium
        lines that are neither a trail nor a road race (nordic walking...).

    Examples
    --------
    >>> discipline_of("CR", "Cross de la Bachasse", "Cross long")
    'cross'
    >>> discipline_of("HS", "Trail des Cabornis", "Trail 30 km")
    'trail'
    >>> discipline_of("HS", "10 km de Lyon", "10 km")
    'route'
    >>> discipline_of("PI", "Meeting", "100m") is None
    True
    """
    if _NOT_OUTDOOR.search(event):
        return None
    if family == "CR":
        trail = TRAIL_RX.search(competition) and not re.search(
            "cross", competition, re.I
        )
        return "trail" if trail else "cross"
    if family != "HS":
        return None
    if TRAIL_RX.search(competition) or TRAIL_RX.search(event):
        return "trail"
    if distance_km(event, "") is not None:
        return "route"
    return None


def distance_km(event: str, competition: str) -> float | None:
    """Distance of a race in kilometres, read from its names.

    The event name is read first; the competition name is only used when the
    event name carries no distance.

    Examples
    --------
    >>> distance_km("Semi-marathon", "")
    21.0975
    >>> distance_km("Course 12,5 km", "")
    12.5
    >>> distance_km("Epreuve", "Trail 30 km de Vaulx")
    30.0
    >>> distance_km("Epreuve", "Cross") is None
    True
    """
    for text in (event, competition):
        m = _KM.search(text)
        if m:
            return float(m.group(1).replace(",", "."))
        if re.search(r"semi|1/2", text, re.I):
            return _SEMI_KM
        if re.search(r"marathon", text, re.I):
            return _MARATHON_KM
    return None


#: Spelling variants and sponsor suffixes of the same course (after accent
#: folding and lower-casing).  Extend it when two editions are not grouped.
COURSE_ALIASES: dict[str, str] = {
    "papilottes": "papillotes",
    "feysine": "feyssine",
    "venissiane": "venissiane",
}
_SPONSOR = re.compile(r"\s(?:by|lafuma|harmonie mutuelle)\b.*$")
_LEADING_ARTICLE = re.compile(r"^(?:la|le|les|l)\s+")

#: Accented spelling of words that SI-FFA often writes without accents.
WORD_ACCENTS: dict[str, str] = {
    "foulee": "foulée", "foulees": "foulées", "venissiane": "vénissiane",
    "givre": "givré", "drome": "drôme", "ardeche": "ardèche", "rhone": "rhône",
    "metropole": "métropole", "generations": "générations", "edition": "édition",
    "beaujolais": "beaujolais", "saintelyon": "saintélyon", "ete": "été",
    "etape": "étape", "ecole": "école", "departemental": "départemental",
    "regional": "régional", "defi": "défi", "cote": "côte", "cotes": "côtes",
    "montee": "montée", "marathon": "marathon", "heroes": "héros",
}  # fmt: skip
_SMALL = {
    "de",
    "du",
    "des",
    "la",
    "le",
    "les",
    "d",
    "l",
    "et",
    "en",
    "au",
    "aux",
    "sur",
    "à",
    "a",
    "by",
}


def course_label(variants: Iterable[str]) -> str:
    """Display name of a course from the spellings found in the exports.

    A spelling that is neither all upper case nor all lower case is preferred
    (the most accented, then the most frequent); otherwise the most frequent
    one is put in title case.  Missing accents of :data:`WORD_ACCENTS` are
    restored.  Year and edition numbers are removed.

    Examples
    --------
    >>> course_label(["FOULEE VENISSIANE", "Foulee Venissiane"])
    'Foulée Vénissiane'
    >>> course_label(["CROSS DE LA BACHASSE", "Cross de la Bachasse 2024"])
    'Cross de la Bachasse'
    """
    cnt = collections.Counter(re.sub(r"\s+", " ", v).strip() for v in variants)

    def clean(v: str) -> str:
        v = _YEAR.sub(" ", v)
        v = _EDITION.sub(" ", v)
        return re.sub(r"\s+", " ", re.sub(r"\s*[-–]\s*$", "", v.strip())).strip(" -–")

    def accents(v: str) -> int:
        return sum(
            1
            for c in v
            if unicodedata.combining(unicodedata.normalize("NFD", c)[1:] or " ")
        )

    mixed = [v for v in cnt if v != v.upper() and v != v.lower()]
    best = (
        max(mixed, key=lambda v: (accents(v), cnt[v]))
        if mixed
        else cnt.most_common(1)[0][0]
    )
    best = clean(best)
    out = []
    for i, w in enumerate(best.split(" ")):
        low = w.lower()
        fold = "".join(
            c for c in unicodedata.normalize("NFD", low) if not unicodedata.combining(c)
        )
        if w == w.upper() or w == w.lower():
            base = WORD_ACCENTS.get(fold, low)
            if low in _SMALL and i > 0:
                w = base
            else:
                w = "-".join(x[:1].upper() + x[1:] for x in base.split("-"))
                w = re.sub(r"(?<=')(\w)", lambda m: m.group(1), w)
        elif fold in WORD_ACCENTS and low == fold:
            w = w[:1] + WORD_ACCENTS[fold][1:]
        head, sep, tail = w.rpartition("'")
        tfold = "".join(
            c
            for c in unicodedata.normalize("NFD", tail.lower())
            if not unicodedata.combining(c)
        )
        if sep and tfold in WORD_ACCENTS and tail.lower() == tfold:
            w = head + sep + tail[:1] + WORD_ACCENTS[tfold][1:]
        if i > 0 and w.lower() in _SMALL:
            w = w.lower()
        m = re.fullmatch(r"([LlDd])'(\w.*)", w)
        if m and i > 0:
            w = m.group(1).lower() + "'" + m.group(2)[:1].upper() + m.group(2)[1:]
        out.append(w)
    return " ".join(out)


def course_key(competition: str) -> str:
    """Key shared by the editions of a recurring course (year and edition removed).

    Examples
    --------
    >>> course_key("Cross de la Bachasse 2025") == course_key("CROSS DE LA BACHASSE")
    True
    >>> course_key("Cross d'Echirolles - 9ème édition")
    "cross d'echirolles"
    """
    s = unicodedata.normalize("NFD", competition.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = _YEAR.sub(" ", s)
    s = _EDITION.sub(" ", s)
    s = re.sub(r"[-–/(),:]", " ", s)
    s = _SPONSOR.sub("", " " + s).strip()
    s = _LEADING_ARTICLE.sub("", s)
    parts = [COURSE_ALIASES.get(w, w) for w in s.split()]
    # drop trailing connectors left by the removals
    while parts and parts[-1] in {"de", "du", "des", "la", "le", "les", "d", "l", "et"}:
        parts.pop()
    return " ".join(parts)[:60]


@dataclass
class OutdoorResult:
    """One cross-country, road-race or trail result of a club athlete.

    Parameters
    ----------
    discipline : {"cross", "route", "trail"}
        Discipline of the line.
    event : str
        Event name as exported.
    distance_km : float or None
        Distance read from the names (``None`` for cross-country).
    value : float or None
        Time in seconds; ``None`` without a valid time (cross-country is often
        ranked by place only).
    perf_text : str
        Result as written in SI-FFA.
    place : int or None
        Place in the race (category group of the race).
    category, sex, birth_year : str
        Athlete category (upper case), sex (``"M"``, ``"F"`` or ``""``) and birth year.
    date : datetime.date
        Date of the competition.
    city, competition, course, course_name : str
        Place, competition name, its :func:`course_key` and its display
        name (:func:`course_label`, shared by all editions).
    competition_level : str
        ``NIVEAU_COMPET`` (``"DP"``, ``"RG"``, ``"NA"``, ``"IN"``...).
    last_name, first_name, licence, origin_club : str
        Athlete identity and section (``"ACL"``, ``"ACD"``, ``"ACM"``, ``"ACT"`` or ``""``).
    source : str
        Export file the line comes from.
    flags : int
        Highlight bits (:data:`PODIUM`, :data:`TOP10`, :data:`BEST_PLACE`,
        :data:`BEST_TIME`, :data:`BEST_COURSE`, :data:`IN_RECORDS`), set by :func:`mark_highlights`.
    """

    discipline: str
    event: str
    distance_km: float | None
    value: float | None
    perf_text: str
    place: int | None
    category: str
    sex: str
    birth_year: str
    date: datetime.date
    city: str
    competition: str
    course: str
    course_name: str
    competition_level: str
    last_name: str
    first_name: str
    licence: str
    origin_club: str
    source: str = ""
    flags: int = field(default=0)

    @property
    def date_int(self) -> int:
        """Date as the sortable integer ``YYYYMMDD``."""
        return self.date.year * 10000 + self.date.month * 100 + self.date.day

    @property
    def athlete_key(self) -> str:
        """Licence when known, else the concatenated names (same rule as :class:`ClubResult`)."""
        return self.licence or (self.last_name + self.first_name)

    @property
    def pace(self) -> float | None:
        """Pace in minutes per kilometre, when a time and a distance are known."""
        if self.value and self.distance_km:
            return self.value / 60 / self.distance_km
        return None


@dataclass
class OutdoorHistory:
    """Result of :func:`build_outdoor_results`.

    Parameters
    ----------
    results : list of OutdoorResult
        Results sorted by date.
    ignored : collections.Counter
        Off-stadium event names that are not cross, trail or road races, with their counts.
    no_result : int
        Lines of the three disciplines with neither a time nor a place.
    duplicates_removed : int
        Duplicated lines removed (same rule as :func:`~athletics_performance.siffa.build_club_results`).
    """

    results: list[OutdoorResult]
    ignored: collections.Counter
    no_result: int = 0
    duplicates_removed: int = 0


def build_outdoor_results(
    rows: list[list[str]],
    club_results: Iterable[ClubResult] | None = None,
    diagnostics: Diagnostics | None = None,
) -> OutdoorHistory:
    """Build the cross-country, road-race and trail results of raw SI-FFA rows.

    Parameters
    ----------
    rows : list of list of str
        Raw rows from :func:`~athletics_performance.siffa.read_siffa_exports`.
    club_results : iterable of ClubResult, optional
        Results already attached to the records workbook by
        :func:`~athletics_performance.siffa.build_club_results`; the road races
        among them get the :data:`IN_RECORDS` flag so that a page can avoid
        showing them twice.
    diagnostics : Diagnostics, optional
        Receives an information line.

    Returns
    -------
    OutdoorHistory
        Individual results only (relay lines are skipped), highlights marked.
    """
    diag = diagnostics or Diagnostics(echo=False)
    attached = {
        (c.athlete_key, c.date_int, c.perf_text)
        for c in (club_results or ())
        if c.family in ("HS", "MA") and not c.is_relay
    }
    seen: set = set()
    results: list[OutdoorResult] = []
    ignored: collections.Counter = collections.Counter()
    removed = no_result = 0
    for r in rows:
        k = (r[1], r[0], r[12], r[37], r[19], r[18], r[16], r[15], r[13][:20])
        if k in seen:
            removed += 1
            continue
        seen.add(k)
        if r[_RELAYDETAIL].strip():
            continue
        event, comp = _event_name(r), r[_COMP]
        disc = discipline_of(r[_FAMILY], comp, event)
        if disc is None:
            if r[_FAMILY] == "HS":
                ignored[event] += 1
            continue
        d = r[_DATE].strip()
        text = r[_REAL].strip() or r[_PERF].strip()
        parsed = parse_siffa_value(text)
        value = (
            parsed[0]
            if parsed and parsed[1] == "s" and not text.startswith("'")
            else None
        )
        place = int(r[_PLACE]) if r[_PLACE].strip().isdigit() else None
        km = None if disc == "cross" else distance_km(event, comp)
        if value is not None and km and not _MIN_PACE <= value / 60 / km <= _MAX_PACE:
            value = None  # impossible pace: distance misread or typo
        if value is None and place is None:
            no_result += 1
            continue
        res = OutdoorResult(
            discipline=disc,
            event=event,
            distance_km=km,
            value=value,
            perf_text=text,
            place=place,
            category=r[_CATEG].strip().upper(),
            sex=r[_SEX] if r[_SEX] in ("M", "F") else "",
            birth_year=r[_BIRTH],
            date=datetime.date(int(d[6:]), int(d[3:5]), int(d[:2])),
            city=r[4],
            competition=comp[:60],
            course=course_key(comp),
            course_name="",
            competition_level=r[_LEVEL_COMP].strip().upper(),
            last_name=r[_LAST].strip(),
            first_name=r[_FIRST].strip(),
            licence=r[_LICENCE].strip(),
            origin_club=(r[_ORIGIN] if len(r) > _ORIGIN else "").strip().upper(),
            source=r[_SOURCE],
        )
        if (
            disc == "route"
            and (res.athlete_key, res.date_int, res.perf_text) in attached
        ):
            res.flags |= IN_RECORDS
        results.append(res)
    results.sort(key=lambda x: (x.date, x.course, x.last_name))
    spell: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for x in results:
        spell[x.course][x.competition] += 1
    names = {k: course_label(c.elements()) for k, c in spell.items()}
    for x in results:
        x.course_name = names[x.course]
    mark_highlights(results)
    if removed:
        diag.info(f"     hors stade : {removed} doublon(s) retiré(s)")
    return OutdoorHistory(results, ignored, no_result, removed)


def mark_highlights(results: list[OutdoorResult]) -> None:
    """Set the highlight bits of *results* in place.

    * place 1-3 -> :data:`PODIUM`, 4-10 -> :data:`TOP10`, 11-25 -> :data:`TOP25`;
    * :data:`BEST_PLACE`: better place than ever before on the same course
      (kept only within the first :data:`BEST_PLACE_MAX` places);
    * :data:`BEST_TIME` ("PB"): road races over a standard distance (5 km,
      10 km, half and full marathon) only, faster than any previous run of the
      athlete on that distance, whatever the course;
    * :data:`BEST_COURSE` ("record sur ce parcours"): road races and trails,
      faster than any previous run of the athlete on the same course and
      distance (rounded to 0.5 km).  A first run is never a record.
    """
    best_place: dict[tuple[str, str], int] = {}
    best_time: dict[tuple, float] = {}
    best_course: dict[tuple, float] = {}
    for r in sorted(results, key=lambda x: x.date):
        if r.place is not None:
            if r.place <= 3:
                r.flags |= PODIUM
            elif r.place <= 10:
                r.flags |= TOP10
            elif r.place <= 25:
                r.flags |= TOP25
            key = (r.athlete_key, r.course)
            before = best_place.get(key)
            if before is not None and r.place < before and r.place <= BEST_PLACE_MAX:
                r.flags |= BEST_PLACE
            best_place[key] = r.place if before is None else min(before, r.place)
        if r.value is not None and r.distance_km and r.discipline != "cross":
            ckey: tuple = (r.athlete_key, r.course, round(r.distance_km * 2))
            before_c = best_course.get(ckey)
            if before_c is not None and r.value < before_c:
                r.flags |= BEST_COURSE
            best_course[ckey] = r.value if before_c is None else min(before_c, r.value)
            std = (
                standard_road_distance(r.distance_km)
                if r.discipline == "route"
                else None
            )
            if std:
                skey = (r.athlete_key, std)
                before_t = best_time.get(skey)
                if before_t is not None and r.value < before_t:
                    r.flags |= BEST_TIME
                best_time[skey] = (
                    r.value if before_t is None else min(before_t, r.value)
                )


def week_highlights(
    results: Iterable[OutdoorResult], start: datetime.date, days: int = 7
) -> list[OutdoorResult]:
    """Highlighted outdoor results of the *days* days from *start*, best first.

    Highlights are top 3, top 10, top 25, PB and course records.
    Cross-country and trails are ordered by place, road races by place then
    pace.

    Examples
    --------
    >>> week_highlights([], datetime.date(2026, 12, 1))
    []
    """
    end = start + datetime.timedelta(days=days)
    sel = [
        r
        for r in results
        if start <= r.date < end
        and r.flags & (PODIUM | TOP10 | TOP25 | BEST_TIME | BEST_COURSE)
    ]
    sel.sort(key=lambda r: (r.place if r.place is not None else 10**6, r.pace or 99))
    return sel
