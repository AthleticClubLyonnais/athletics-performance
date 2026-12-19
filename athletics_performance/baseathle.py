"""Read the results published by the federation on athle.fr ("base" des résultats).

The public page ``bases/liste.aspx?frmbase=resultats`` lists the results of a
club for a season, 250 lines per page, **most recent first**.  This module

* builds the query URL (:class:`BaseAthleQuery`; the club number is a plain
  parameter, nothing is tied to a particular club),
* parses a page (:func:`parse_base_athle_page`) and its lines
  (:class:`BaseAthleResult`),
* downloads the pages back to a given date (:func:`fetch_base_athle`), and
* lays the lines out like a SI-FFA export (:func:`to_siffa_rows`,
  :func:`write_siffa_csv`) so that the usual tools (:func:`build_club_results`,
  :func:`read_siffa_exports`...) apply unchanged.

What the page does **not** give, compared with a SI-FFA export: licence number,
competition name and number, event code, wind type, relay members and the
adjusted time of hand-timed races.  The corresponding columns stay empty
(``CODE_EPREUVE`` holds a stable pseudo-code derived from the event name).
The year of a result is the *season* of the query: on athle.fr a season is a
civil year (results run from January to December of ``frmsaison``).

Examples
--------
>>> q = BaseAthleQuery(club="075901", season=2026)
>>> q.url(position=1)  # doctest: +ELLIPSIS
'https://www.athle.fr/bases/liste.aspx?frmpostback=true&frmbase=resultats&frmmode=1&frmespace=0&frmsaison=2026&frmclub=075901&...&frmposition=1'
>>> parse_base_athle_result("14. 5m73 (+0.4)")
BaseAthlePerf(place=14, text='5m73', real_text='', wind='+0.4', reaction='', status='', flag='', not_counted=False)
"""

from __future__ import annotations

import csv
import datetime
import re
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser

from .diagnostics import Diagnostics
from .formatting import normalize_label
from .siffa import SIFFA_COLUMNS, SIFFA_NCOL

BASE_ATHLE_URL = "https://www.athle.fr/bases/liste.aspx"

#: Number of result lines per page (``frmposition`` is the page index).
PAGE_SIZE = 250

# Column positions in SIFFA_COLUMNS that this module fills.
_IDX = {name: i for i, name in enumerate(SIFFA_COLUMNS)}

_STATUSES = frozenset({"NP", "NC", "AB", "DQ", "NM", "DNS", "DNF", "DSQ", "FOR"})


# ─────────────────────────────── query and URL ───────────────────────────────
@dataclass(frozen=True)
class BaseAthleQuery:
    """Search of the "résultats" base (every filter is optional but the season).

    Parameters
    ----------
    season : int
        The ``frmsaison`` value; also the year given to the dates of the lines.
    club : str
        FFA club number (6 characters, e.g. ``"075901"``).
    licence, last_name, first_name, sex, department, league, competition : str
        Other filters of the page (``frmlicence``, ``frmnom``, ``frmprenom``,
        ``frmsexe``, ``frmdepartement``, ``frmligue``, ``frmcomprch``).
    """

    season: int
    club: str = ""
    licence: str = ""
    last_name: str = ""
    first_name: str = ""
    sex: str = ""
    department: str = ""
    league: str = ""
    competition: str = ""

    def url(self, position: int = 0) -> str:
        """URL of the page *position* (0 = first page of 250 lines)."""
        params = [
            ("frmpostback", "true"),
            ("frmbase", "resultats"),
            ("frmmode", "1"),
            ("frmespace", "0"),
            ("frmsaison", str(self.season)),
            ("frmclub", self.club),
            ("frmlicence", self.licence),
            ("frmnom", self.last_name),
            ("frmprenom", self.first_name),
            ("frmsexe", self.sex),
            ("frmdepartement", self.department),
            ("frmligue", self.league),
            ("frmcomprch", self.competition),
            ("frmposition", str(position)),
        ]
        return BASE_ATHLE_URL + "?" + urllib.parse.urlencode(params)


# ─────────────────────────────── page parsing ────────────────────────────────
class _PageParser(HTMLParser):
    """Collect the rows of the ``ctnResultats`` table (nested tables ignored)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[tuple[str, list[tuple[str, str]]]] = []
        self._depth = 0  # depth of <table> nesting once inside ctnResultats
        self._row: list[tuple[str, str]] | None = None
        self._row_class = ""
        self._cell: list[str] | None = None
        self._cell_tag = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table":
            if self._depth:
                self._depth += 1
            elif a.get("id") == "ctnResultats":
                self._depth = 1
            return
        if self._depth != 1:
            return
        if tag == "tr":
            self._row, self._row_class = [], a.get("class") or ""
        elif tag in ("td", "th") and self._row is not None:
            self._cell, self._cell_tag = [], tag
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag):
        if tag == "table" and self._depth:
            self._depth -= 1
            return
        if self._depth != 1:
            return
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            text = " ".join("".join(self._cell).replace("\xa0", " ").split())
            self._row.append((self._cell_tag, text))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append((self._row_class, self._row))
            self._row = None

    def handle_data(self, data):
        if self._depth == 1 and self._cell is not None:
            self._cell.append(data)


@dataclass(frozen=True)
class BaseAthleLine:
    """Raw cells of one result line, with the club header it appears under."""

    cells: tuple[str, ...]
    club_label: str = ""
    league: str = ""
    department: str = ""


@dataclass(frozen=True)
class BaseAthlePage:
    """A parsed page of results."""

    lines: tuple[BaseAthleLine, ...]
    page: int = 1  #: page number as displayed (1-based)
    pages: int = 1  #: number of pages of the search
    total: int = 0  #: number of results of the search


_CLUB_HEADER = re.compile(r"^(.+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*)$")


def parse_base_athle_page(html: str) -> BaseAthlePage:
    """Parse the HTML of a ``bases/liste.aspx?frmbase=resultats`` page.

    Result lines are the 10-cell rows of the ``ctnResultats`` table; the
    one-cell rows give the paging (``Page > 001/016``, ``3945 résultats``) and
    the club of the lines that follow (``LABEL | LIGUE | DEPARTMENT``).

    Returns
    -------
    BaseAthlePage
        An empty page when the table is absent (e.g. no result).
    """
    p = _PageParser()
    p.feed(html)
    page, pages, total = 1, 1, 0
    club, league, dept = "", "", ""
    lines: list[BaseAthleLine] = []
    for row_class, cells in p.rows:
        if len(cells) == 1:
            text = cells[0][1]
            m = re.search(r"Page\s*>\s*(\d+)\s*/\s*(\d+)", text)
            if m:
                page, pages = int(m.group(1)), int(m.group(2))
                t = re.search(r"(\d[\d ]*)\s+résultats?", text[m.end() :])
                total = int(t.group(1).replace(" ", "")) if t else 0
            elif "detail" in row_class:
                continue
            else:
                h = _CLUB_HEADER.match(text)
                if h:
                    club, league, dept = (
                        h.group(1).rstrip("* ").strip(),
                        h.group(2),
                        h.group(3),
                    )
        elif len(cells) >= 9 and cells[0][0] == "td" and "detail" not in row_class:
            lines.append(
                BaseAthleLine(tuple(c[1] for c in cells[:9]), club, league, dept)
            )
    return BaseAthlePage(tuple(lines), page, pages, total)


# ───────────────────────────── result line parsing ───────────────────────────
@dataclass(frozen=True)
class BaseAthlePerf:
    """Content of the "Résultat" cell."""

    place: int | None = None
    text: str = ""  #: official result (``"14'12''"``, ``"5m82"``, ``"3 884 pts"``)
    real_text: str = ""  #: real (chip) time given in brackets, if any
    wind: str = ""  #: ``"+0.4"``
    reaction: str = ""  #: reaction time, e.g. in relays
    status: str = (
        ""  #: ``NP``, ``NC``, ``AB``, ``DQ``, ``NM``... when there is no result
    )
    flag: str = ""  #: ``q``, ``Q``, ``qi``, ``qe`` (qualification marks)
    not_counted: bool = False  #: ``(NC)``: not counted for the rankings


def parse_base_athle_result(text: str) -> BaseAthlePerf:
    """Parse the "Résultat" cell.

    Examples
    --------
    >>> parse_base_athle_result("40. 14'12'' (14'11'')").real_text
    "14'11''"
    >>> parse_base_athle_result("1. 11''61 (-0.2) q").flag
    'q'
    >>> parse_base_athle_result("NP (-1.2)")
    BaseAthlePerf(place=None, text='', real_text='', wind='-1.2', reaction='', status='NP', flag='', not_counted=False)
    >>> parse_base_athle_result("12. 3 884 pts").text
    '3 884 pts'
    """
    s = " ".join(text.replace("\xa0", " ").split())
    place: int | None = None
    m = re.match(r"^(\d+)\.\s+(.*)$", s)
    if m:
        place, s = int(m.group(1)), m.group(2)
    groups = re.findall(r"\(([^)]*)\)", s)
    core = " ".join(re.sub(r"\s*\([^)]*\)", "", s).split())
    core = re.sub(r"^(\d+)k(\d+m)$", r"\1km\2", core)  # 24 h races: 113k900m
    flag = ""
    f = re.match(r"^(.*?)\s+(qi|qe|q|Q)$", core)
    if f:
        core, flag = f.group(1), f.group(2)
    wind = real = reaction = ""
    not_counted = False
    for g in groups:
        g = g.strip()
        if re.fullmatch(r"[+-]\d+(?:[.,]\d+)?", g):
            wind = g.replace(",", ".")
        elif g == "NC":
            not_counted = True
        elif re.fullmatch(r"\d+[.,]\d+", g):
            reaction = g.replace(",", ".")
        elif "'" in g or re.search(r"\dh", g):
            real = g
    status = ""
    if re.fullmatch(r"[A-Z]{2,3}", core) and core in _STATUSES:
        status, core = core, ""
    return BaseAthlePerf(place, core, real, wind, reaction, status, flag, not_counted)


def split_name(full: str) -> tuple[str, str]:
    """Split ``"DE LA SALLE Lou"`` into ``("DE LA SALLE", "Lou")``.

    The family name is the leading run of upper-case words.

    Examples
    --------
    >>> split_name("BOUCARD Matis")
    ('BOUCARD', 'Matis')
    >>> split_name("DE LA SALLE Lou")
    ('DE LA SALLE', 'Lou')
    >>> split_name("DUPEZ-ENJALBERT Nicolas")
    ('DUPEZ-ENJALBERT', 'Nicolas')
    >>> split_name("")
    ('', '')
    """
    tokens = full.split()
    if not tokens:
        return "", ""
    n = 0
    while (
        n < len(tokens)
        and tokens[n].upper() == tokens[n]
        and any(c.isalpha() for c in tokens[n])
    ):
        n += 1
    if n == len(tokens):  # everything upper case: the last word is the first name
        n = max(len(tokens) - 1, 1)
    return " ".join(tokens[:n]), " ".join(tokens[n:])


def _family_of(event: str) -> str:
    """Competition family of SI-FFA deduced from the event name."""
    n = normalize_label(event)
    if "salle" in n or "pistecourte" in n:
        return "SA"
    if "cross" in n:
        return "CR"
    if re.search(r"route|marathon|trail|km|marchenordique", n) and "piste" not in n:
        return "HS"
    return "PI"


@dataclass(frozen=True)
class BaseAthleResult:
    """One result line of the base, interpreted."""

    date: datetime.date
    last_name: str
    first_name: str
    event: str  #: event as displayed, without the category label
    event_label: str  #: event cell as displayed (``"60m - Salle / TCF"``)
    category_label: (
        str  #: text after `` / `` in the event cell (``"TCF"``, ``"Elite M"``)
    )
    perf: BaseAthlePerf
    round: str
    category: str  #: athlete category (``"SE"``, ``"CA"``, ``"M4"``...)
    sex: str  #: ``"M"``, ``"F"`` or ``"X"`` (mixed relay)
    birth_year: str
    points: str
    level: str
    city: str
    is_relay: bool
    club_label: str = ""
    league: str = ""
    department: str = ""

    @property
    def athlete_name(self) -> str:
        """``"LAST First"`` as displayed."""
        return f"{self.last_name} {self.first_name}".strip()

    def to_siffa_row(
        self, club_id: str = "", source: str = "base_athle", origin: str = ""
    ) -> list[str]:
        """The line laid out like a SI-FFA row (76 columns + source + origin)."""
        r = [""] * SIFFA_NCOL
        d = self.date

        def put(col: str, value: object) -> None:
            r[_IDX[col]] = "" if value is None else str(value)

        put("DATE_COMPET", d.strftime("%d/%m/%Y"))
        put("VILLE_COMPET", self.city)
        put("FAMILLE_COMPET", _family_of(self.event))
        put("CODE_EPREUVE", "BA-" + normalize_label(self.event))
        put("NOM_EPREUVE", self.event_label)
        put("NOM_SERIE", self.round)
        put("PLACE", self.perf.place)
        put("PERF_FORMATEE", self.perf.text or self.perf.status)
        put("PERF_RELLE_FORMATEE", self.perf.real_text)
        put("QUALIFICATION", self.perf.flag)
        put("NIVEAU", self.level)
        put("POINT", self.points)
        put("VENT", self.perf.wind.replace(".", ","))
        put("NOM", self.last_name)
        put("PRENOM", self.first_name)
        put("CATEG_ATHLETE", self.category)
        put("SEXE_ATHLETE", self.sex if self.sex in ("M", "F") else "")
        put("ANNEE_NAISSANCE", self.birth_year)
        put("NO_CLUB", club_id)
        put("CLUB", self.club_label)
        put("DEPT_ATHLETE", self.department)
        put("LIGUE_ATHLETE", self.league)
        if self.is_relay:
            put("DETAIL_RELAIS", "?")  # members are not given by the page
        return [*r, source, origin]


_INFO = re.compile(r"^(?P<cat>[A-Z0-9]*?)(?P<sex>[MFX])/(?P<yy>\d\d)?$")


def parse_base_athle_line(
    line: BaseAthleLine | Sequence[str], season: int
) -> BaseAthleResult | None:
    """Interpret the 9 cells of a result line (``None`` if the date is unreadable).

    Parameters
    ----------
    line : BaseAthleLine or sequence of 9 str
        Cells: name, event, result, round, info (category/year), points,
        level, date (``dd/mm``), city.
    season : int
        Year given to the date.
    """
    if isinstance(line, BaseAthleLine):
        cells, club, league, dept = (
            line.cells,
            line.club_label,
            line.league,
            line.department,
        )
    else:
        cells, club, league, dept = tuple(line), "", "", ""
    name, event_cell, result, rnd, info, points, level, date, city = cells[:9]
    m = re.fullmatch(r"(\d\d)/(\d\d)", date.strip())
    if not m:
        return None
    try:
        day = datetime.date(season, int(m.group(2)), int(m.group(1)))
    except ValueError:  # 29/02 of a non-leap year
        return None
    event, _, cat_label = event_cell.partition(" / ")
    cat_label = cat_label.strip()
    im = _INFO.match(info.strip())
    category = sex = birth = ""
    if im:
        category, sex = im.group("cat"), im.group("sex")
        yy = im.group("yy")
        if yy:
            year = 2000 + int(yy)
            birth = str(year if year <= season else year - 100)
    last, first = split_name(name)
    is_relay = not name.strip()
    return BaseAthleResult(
        date=day,
        last_name=last,
        first_name=first,
        event=event.strip(),
        event_label=event_cell.strip(),
        category_label=cat_label,
        perf=parse_base_athle_result(result),
        round=rnd.strip(),
        category=category,
        sex=sex,
        birth_year=birth,
        points=points.strip(),
        level=level.strip(),
        city=city.strip(),
        is_relay=is_relay,
        club_label=club,
        league=league,
        department=dept,
    )


# ──────────────────────────────── downloading ────────────────────────────────
Fetcher = Callable[[str], str]


def http_fetcher(
    user_agent: str = "Mozilla/5.0 (compatible; athletics-performance)",
    timeout: float = 60.0,
) -> Fetcher:
    """Default page downloader (standard library, UTF-8 with cp1252 fallback)."""

    def fetch(url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": user_agent})
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            raw = resp.read()
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("cp1252", errors="replace")

    return fetch


def months_ago(months: int, today: datetime.date | None = None) -> datetime.date:
    """Same day *months* months before *today* (clamped to the month length).

    Examples
    --------
    >>> months_ago(3, datetime.date(2026, 12, 19))
    datetime.date(2026, 9, 19)
    >>> months_ago(12, datetime.date(2026, 3, 31))
    datetime.date(2025, 3, 31)
    >>> months_ago(1, datetime.date(2026, 3, 31))
    datetime.date(2026, 2, 28)
    """
    today = today or datetime.date.today()
    total = today.year * 12 + today.month - 1 - months
    y, m = divmod(total, 12)
    m += 1
    last = (
        datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)
    ).day
    return datetime.date(y, m, min(today.day, last))


@dataclass
class BaseAthleHistory:
    """Result of :func:`fetch_base_athle`."""

    results: list[BaseAthleResult] = field(default_factory=list)
    pages_read: int = 0
    unreadable: int = 0  #: lines whose date could not be read

    def to_siffa_rows(self, club_id: str = "", origin: str = "") -> list[list[str]]:
        """All results as SI-FFA-like rows (see :func:`to_siffa_rows`)."""
        return to_siffa_rows(self.results, club_id, origin)


def iter_base_athle_pages(
    query: BaseAthleQuery,
    fetcher: Fetcher | None = None,
    *,
    since: datetime.date | None = None,
    max_pages: int | None = None,
    pause: float = 1.0,
) -> Iterator[BaseAthlePage]:
    """Yield the pages of a search, newest first, until *since* is passed.

    The base lists the most recent results first, so reading stops at the first
    page that contains a line older than *since* (or at the last page).
    """
    fetch = fetcher or http_fetcher()
    position = 0
    while True:
        page = parse_base_athle_page(fetch(query.url(position)))
        yield page
        position += 1
        if not page.lines or position >= page.pages:
            return
        if max_pages is not None and position >= max_pages:
            return
        if since is not None:
            oldest = parse_base_athle_line(page.lines[-1], query.season)
            if oldest is not None and oldest.date < since:
                return
        if pause:
            time.sleep(pause)


def fetch_base_athle(
    club: str,
    since: datetime.date | None = None,
    until: datetime.date | None = None,
    *,
    fetcher: Fetcher | None = None,
    max_pages: int | None = None,
    pause: float = 1.0,
    diagnostics: Diagnostics | None = None,
    **filters: str,
) -> BaseAthleHistory:
    """Download the results of *club* between two dates.

    Seasons are read from the one of *until* back to the one of *since*
    (a period over New Year needs two seasons).

    Parameters
    ----------
    club : str
        FFA club number.
    since : datetime.date, optional
        Oldest date to keep (default: the whole season of *until*).
    until : datetime.date, optional
        Most recent date to keep (default: today).
    fetcher : callable, optional
        ``url -> html``; default :func:`http_fetcher`.  Passing a function that
        reads saved pages makes the call work offline.
    max_pages : int, optional
        Safety limit of pages per season.
    pause : float
        Seconds to wait between two downloads (be gentle with the site).
    diagnostics : Diagnostics, optional
        Receives an information line per season.
    **filters
        Other :class:`BaseAthleQuery` filters (``licence``, ``last_name``...).

    Returns
    -------
    BaseAthleHistory
        Results newest first.
    """
    diag = diagnostics or Diagnostics(echo=False)
    until = until or datetime.date.today()
    first_season = since.year if since else until.year
    hist = BaseAthleHistory()
    for season in range(until.year, first_season - 1, -1):
        query = BaseAthleQuery(season=season, club=club, **filters)
        kept = 0
        for page in iter_base_athle_pages(
            query, fetcher, since=since, max_pages=max_pages, pause=pause
        ):
            hist.pages_read += 1
            for line in page.lines:
                res = parse_base_athle_line(line, season)
                if res is None:
                    hist.unreadable += 1
                    continue
                if (since and res.date < since) or res.date > until:
                    continue
                hist.results.append(res)
                kept += 1
        diag.info(f"     base athle.fr {season} : {kept} résultat(s) retenu(s)")
    return hist


# ─────────────────────────── SI-FFA-like table output ────────────────────────
def to_siffa_rows(
    results: Sequence[BaseAthleResult], club_id: str = "", origin: str = ""
) -> list[list[str]]:
    """Lay results out like :func:`read_siffa_exports` rows (78 values each).

    The rows can be given to :func:`build_club_results`.
    """
    return [r.to_siffa_row(club_id, origin=origin) for r in results]


def write_siffa_csv(
    results: Sequence[BaseAthleResult], path: str, club_id: str = "", origin: str = ""
) -> int:
    """Write results as a SI-FFA style CSV (``;``, UTF-8, 76 columns + ``LICENCE``).

    The file is read back by :func:`read_siffa_exports`.  Returns the number of
    lines written.
    """
    rows = to_siffa_rows(results, club_id, origin)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=";", lineterminator="\n")
        w.writerow([*SIFFA_COLUMNS, "LICENCE"])
        for r in rows:
            w.writerow([*r[:SIFFA_NCOL], r[SIFFA_NCOL + 1]])
    return len(rows)
