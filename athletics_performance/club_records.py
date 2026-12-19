"""Club records workbook and relay record detection.

A club keeps its records in an Excel workbook (sheet ``Records``, one row
per event / sex / category, optional sheet ``Verification``).  This module
reads that workbook into :class:`ClubRecord` objects and compares relay
results found in SI-FFA (or typed by hand) with the relay records of the
workbook.
"""

from __future__ import annotations

import collections
import datetime
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from openpyxl import load_workbook

from .diagnostics import Diagnostics
from .formatting import format_result, int_to_date_fr, normalize_label
from .privacy import Exclusions
from .rules import SEX_LABELS, normalize_sex

#: Columns that must exist in the ``Records`` sheet.
RECORDS_REQUIRED_COLUMNS = (
    "epreuve",
    "sexe",
    "categorie",
    "record_existe",
    "performance",
    "perf_num",
    "athlete",
    "date_record",
    "lieu",
    "groupe",
    "unite",
    "meilleur_si",
    "relais",
    "mixte",
    "verification",
    "perf_num_comp",
    "date_exacte",
)


#: Default prefix of the records workbooks produced by a pipeline.
RECORDS_FILE_PREFIX = "club_records"


def records_workbook_name(
    day: datetime.date | None = None, prefix: str = RECORDS_FILE_PREFIX
) -> str:
    """File name of a records workbook.

    Parameters
    ----------
    day : datetime.date, optional
        Date of the computation.  ``None`` gives the name of the stable copy
        that is overwritten at each run.
    prefix : str, default ``"club_records"``
        Prefix of the name, e.g. one that identifies your club.

    Returns
    -------
    str
        ``<prefix>_latest.xlsx`` or ``<prefix>_YYYYMMDD.xlsx``.

    Examples
    --------
    >>> records_workbook_name()
    'club_records_latest.xlsx'
    >>> records_workbook_name(datetime.date(2026, 12, 19))
    'club_records_20261219.xlsx'
    >>> records_workbook_name(prefix="ace_records")
    'ace_records_latest.xlsx'
    """
    if day is None:
        return f"{prefix}_latest.xlsx"
    return f"{prefix}_{day:%Y%m%d}.xlsx"


def records_workbook_date(
    name: str, prefix: str = RECORDS_FILE_PREFIX
) -> datetime.date | None:
    """Date written in the name of a records workbook.

    Understands ``<prefix>_YYYYMMDD.xlsx``, optionally followed by a version
    (``<prefix>_YYYYMMDD_v10.xlsx``).  ``<prefix>_latest.xlsx`` carries no date
    and gives ``None``, like any other name.

    Examples
    --------
    >>> records_workbook_date("club_records_20261219.xlsx")
    datetime.date(2026, 12, 19)
    >>> records_workbook_date("club_records_20261124_v10.xlsx")
    datetime.date(2026, 11, 24)
    >>> records_workbook_date("club_records_latest.xlsx") is None
    True
    >>> records_workbook_date("ace_records_20261219.xlsx", prefix="ace_records")
    datetime.date(2026, 12, 19)
    """
    m = re.match(
        rf"^{re.escape(prefix)}_(\d{{8}})(?:_v\d+)?\.xlsx$", name, re.IGNORECASE
    )
    if not m:
        return None
    try:
        return datetime.datetime.strptime(m.group(1), "%Y%m%d").date()
    except ValueError:
        return None


_TRUE = (1, "1")
_BLANK = (None, "")


@dataclass
class ClubRecord:
    """One row of the ``Records`` sheet.

    Attributes
    ----------
    event : str
        Event label (variants differing only by case/spaces are unified).
    sex : str
        ``"M"`` (men), ``"F"`` (women) or ``"X"`` (mixed); a value of the
        workbook that is none of these is kept as written.
    category : str
        Category (``"SE"``, ``"M2"``, ``"VEM2"`` for relays...).
    exists : bool
        ``record_existe`` flag: ``False`` for categories without a record yet.
    performance : str
        Record as displayed (``"10''42"``).
    value, value_comp : float or None
        Numeric value and its "comparable" value (e.g. electronic equivalent);
        see :attr:`value_effective`.
    athlete, date_record, place : str
        Holder, date (``YYYY`` or ``YYYY-MM``) and place of the record.
    exact_date : str or date or None
        Exact date when known.
    group, unit : str
        Event group and unit (``"s"``, ``"m"`` or ``"pts"``).
    better_is : {"min", "max"} or None
        Whether a lower or higher value is better.
    is_relay, mixed : bool
        Relay and mixed-team flags.
    is_individual : bool
        ``True`` when the ``relais`` column is explicitly ``0``.
    verification : str
        Outcome of the SI-FFA check (``"NON RETROUVE"``, a comment, or empty).
    key, year, perf_note, source_pdf, comment : str
        Workbook key, year, notes, source and verification comment.
    """

    event: str
    sex: str
    category: str
    exists: bool
    performance: str
    value: Any
    value_comp: Any
    athlete: str
    date_record: str
    place: str
    exact_date: Any
    group: str
    unit: str
    better_is: str | None
    is_relay: bool
    is_individual: bool
    mixed: bool
    verification: str
    key: str = ""
    year: str = ""
    perf_note: str = ""
    source_pdf: str = ""
    comment: str = ""

    @property
    def value_effective(self) -> Any:
        """``value_comp`` when filled, else ``value`` (raw, may be ``None``)."""
        return self.value_comp if self.value_comp not in _BLANK else self.value

    @property
    def relay_sex(self) -> str:
        """Sex of a relay record: ``"M"``, ``"F"`` or ``"X"`` (mixed).

        A row is mixed when flagged so or when the event name says so, even
        if the sex column disagrees.
        """
        if self.mixed or re.search(r"mixte", self.event, re.IGNORECASE):
            return "X"
        return self.sex

    @property
    def relay_key(self) -> tuple[str, str, str]:
        """``(event, sex, category)`` identifying a relay record."""
        return (self.event, self.relay_sex, self.category)


def read_records_workbook(
    path: str, diagnostics: Diagnostics | None = None
) -> list[ClubRecord]:
    """Read the club records workbook.

    Parameters
    ----------
    path : str
        ``<prefix>_*.xlsx`` file, see :func:`records_workbook_name`
        (sheet ``Records`` required).
    diagnostics : Diagnostics, optional
        Receives an error if the sheet or a column is missing, and a warning
        for event names written in several variants.

    Returns
    -------
    list of ClubRecord
        Empty when the workbook is unusable (an error is recorded).
    """
    diag = diagnostics or Diagnostics(echo=False)
    wb = load_workbook(path, data_only=True)
    if "Records" not in wb.sheetnames:
        diag.error("feuille « Records » absente du classeur")
        return []
    ws = wb["Records"]
    header = [c.value for c in ws[1]]
    missing = [c for c in RECORDS_REQUIRED_COLUMNS if c not in header]
    if missing:
        diag.error("colonnes absentes du classeur : " + ", ".join(missing))
        return []
    rows = [
        dict(zip(header, r)) for r in ws.iter_rows(min_row=2, values_only=True) if r[0]
    ]
    # event names differing only by case/spaces: keep the most frequent variant,
    # on a tie the one with the most capitals
    variants: dict[str, collections.Counter] = collections.defaultdict(
        collections.Counter
    )
    for r in rows:
        variants[normalize_label(r["epreuve"])][r["epreuve"]] += 1
    canon = {
        k: max(v, key=lambda e: (v[e], sum(c.isupper() for c in e)))
        for k, v in variants.items()
    }
    for k, v in variants.items():
        if len(v) > 1:
            diag.warn(
                f"classeur : variantes d'écriture d'une même épreuve {sorted(v)} → « {canon[k]} » "
                "(à corriger dans le classeur)"
            )
    comments: dict[Any, str] = {}
    if "Verification" in wb.sheetnames:
        vs = wb["Verification"]
        vh = [c.value for c in vs[1]]
        for row in vs.iter_rows(min_row=2, values_only=True):
            d = dict(zip(vh, row))
            if d.get("cle"):
                comments[d["cle"]] = d.get("commentaire") or ""
    records = []
    for r in rows:
        records.append(
            ClubRecord(
                event=canon[normalize_label(r["epreuve"])],
                sex=normalize_sex(r["sexe"]) or r["sexe"],
                category=r["categorie"],
                exists=r["record_existe"] in _TRUE,
                performance=r["performance"],
                value=r["perf_num"],
                value_comp=r["perf_num_comp"],
                athlete=r["athlete"],
                date_record=r["date_record"],
                place=r["lieu"],
                exact_date=r["date_exacte"],
                group=r["groupe"],
                unit=r["unite"],
                better_is=r["meilleur_si"],
                is_relay=r["relais"] in _TRUE,
                is_individual=r["relais"] in (0, "0"),
                mixed=r["mixte"] in _TRUE,
                verification=r["verification"],
                key=r.get("cle", ""),
                year=r.get("annee", ""),
                perf_note=r.get("perf_note", ""),
                source_pdf=r.get("source_pdf", ""),
                comment=comments.get(r.get("cle"), ""),
            )
        )
    return records


# ───────────────────────── relays ─────────────────────────
@dataclass(frozen=True)
class RelayResult:
    """A relay result: from SI-FFA or typed by hand.

    Attributes
    ----------
    event, value, date, place : the relay event label, time (s), date (``YYYYMMDD``) and place.
    detail : str
        Team composition, e.g. ``"Anna DUPONT (SEF/95), Bea DURAND (SEF/96)"``.
    category : str
        Team category (``"SE"``, ``"VE"``...).
    sex : str or None
        0 men, 1 women, 2 mixed, ``None`` when unreadable.
    source, club : str
        Origin of the line and club of origin.
    """

    event: str
    value: float
    date: int
    place: str
    detail: str
    category: str
    sex: str | None
    source: str = ""
    club: str = ""


@dataclass(frozen=True)
class BeatenRelayRecord:
    """A relay that beat the workbook record.

    Attributes
    ----------
    event, sex, category : record identification (*sex* is ``"M"``, ``"F"`` or ``"X"``).
    value, date, place, detail : the new relay.
    previous, previous_holder : previous record text and holder.
    source, club : origin of the new relay.
    """

    event: str
    sex: str
    category: str
    value: float
    date: int
    place: str
    detail: str
    previous: str
    previous_holder: str
    source: str = ""
    club: str = ""


@dataclass
class RelayAnalysis:
    """Outcome of :func:`analyze_relays`.

    Attributes
    ----------
    events : list of BeatenRelayRecord
        Relays that beat a record, in chronological order per record.
    patches : dict
        ``relay_key -> BeatenRelayRecord`` of the latest relay per record.
    report : list of list
        Rows for the verification report (see :func:`unverified_records_report`).
    confirmed : dict
        ``relay_key -> date`` of workbook records found in the data.
    """

    events: list[BeatenRelayRecord] = field(default_factory=list)
    patches: dict = field(default_factory=dict)
    report: list[list] = field(default_factory=list)
    confirmed: dict = field(default_factory=dict)


def relay_team_sex(detail: str, event: str) -> str | None:
    """Deduce the sex of a relay team (``"M"``, ``"F"``, ``"X"`` mixed) or ``None``.

    The sex is read from the composition ``"NOM Prénom (CAF/02)"``: the last
    letter of each category code.

    Examples
    --------
    >>> relay_team_sex("A (SEF/95), B (JUF/07)", "4 X 100m")
    'F'
    >>> relay_team_sex("A (SEM/95), B (JUF/07)", "4 X 100m")
    'X'
    >>> relay_team_sex("A", "4 X 100m Mixte")
    'X'
    >>> relay_team_sex("A", "4 X 100m") is None
    True
    """
    sexes = {
        t[-1]
        for t in re.findall(
            r"(?:\(|/)([A-Z0-9]{2,3})(?=\)|/\d{2}\)|,|\s|$)", detail or ""
        )
    } & {"M", "F"}
    if re.search(r"mixte", event or "", re.IGNORECASE):
        return "X"
    if sexes == {"M"}:
        return "M"
    if sexes == {"F"}:
        return "F"
    if sexes == {"M", "F"}:
        return "X"
    return None


def relay_base_event(event: str) -> str:
    """Normalised relay event without the trailing "(mixte)".

    Examples
    --------
    >>> relay_base_event("4 X 100m Mixte") == relay_base_event("4 X 100m")
    True
    """
    return normalize_label(
        re.sub(r"\s*\(?mixte\)?\s*$", "", event, flags=re.IGNORECASE)
    )


def _better(a: float, b: float, minimise: bool) -> bool:
    return a < b - 1e-9 if minimise else a > b + 1e-9


def analyze_relays(
    results: Iterable,
    records: list[ClubRecord],
    manual_relays: Iterable[RelayResult] = (),
    exclusions: Exclusions | None = None,
) -> RelayAnalysis:
    """Compare relay results with the relay records of the workbook.

    Parameters
    ----------
    results : iterable of ClubResult
        History; only relay lines with a composition are considered.
    records : list of ClubRecord
        Workbook records (relay rows are used).
    manual_relays : iterable of RelayResult
        Relays typed by hand.
    exclusions : Exclusions, optional
        Used to hide excluded athletes in the report texts.

    Returns
    -------
    RelayAnalysis
        Beaten records, patches, report rows and confirmed records.
    """
    ex = exclusions or Exclusions(None, [])
    cands: list[RelayResult] = []
    for h in results:
        if not h.is_relay or not h.relay_detail:
            continue
        cands.append(
            RelayResult(
                event=h.event,
                value=h.value,
                date=h.date_int,
                place=h.city,
                detail=h.relay_detail,
                category=h.relay_category,
                sex=relay_team_sex(h.relay_detail, h.event),
                source=h.source,
                club=h.origin_club,
            )
        )
    cands += list(manual_relays)
    rrec = [r for r in records if r.exists and r.is_relay and r.sex in SEX_LABELS]
    keys = {(relay_base_event(r.event), r.relay_sex, r.category) for r in rrec}
    relay_events = {relay_base_event(r.event) for r in rrec}
    out = RelayAnalysis()
    for r in rrec:
        key = (relay_base_event(r.event), r.relay_sex, r.category)
        minimise = (r.better_is or "min") == "min"
        try:
            rv = float(r.value_effective)
        except (TypeError, ValueError):
            continue
        ym = str(r.date_record or "")[:7]
        start = (
            int(ym.replace("-", "") + "01") if re.fullmatch(r"\d{4}-\d\d", ym) else 0
        )
        same = sorted(
            [c for c in cands if (relay_base_event(c.event), c.sex, c.category) == key],
            key=lambda c: c.date,
        )
        best = rv
        text0, holder0 = r.performance, r.athlete
        last = None
        before = None
        for c in same:
            if c.date < start:
                if _better(c.value, rv, minimise) and (
                    before is None or _better(c.value, before.value, minimise)
                ):
                    before = c
                continue
            if _better(c.value, best, minimise):
                ev = BeatenRelayRecord(
                    event=r.event,
                    sex=r.relay_sex,
                    category=r.category,
                    value=c.value,
                    date=c.date,
                    place=c.place,
                    detail=c.detail,
                    previous=text0,
                    previous_holder=holder0,
                    source=c.source,
                    club=c.club,
                )
                out.events.append(ev)
                last = ev
                best = c.value
                text0 = format_result(c.value, r.unit)
                holder0 = c.detail
            elif (
                abs(c.value - best) < 1e-9
                and best == rv
                and last is None
                and (c.date // 100) == start // 100
            ):
                out.confirmed.setdefault(
                    r.relay_key, c.date
                )  # exact date of the workbook record
            elif abs(c.value - best) < 1e-9 and best == rv and last is None:
                out.report.append(
                    [
                        "RELAIS EGALE",
                        r.event,
                        SEX_LABELS.get(r.sex, r.sex),
                        r.category,
                        r.performance,
                        ex.text(c.detail),
                        int_to_date_fr(c.date),
                        c.place,
                        "",
                        "même temps que le record du classeur",
                        "",
                        "",
                    ]
                )
        if last:
            out.patches[r.relay_key] = last
        if before:
            out.report.append(
                [
                    "RELAIS A VERIFIER",
                    r.event,
                    SEX_LABELS.get(r.sex, r.sex),
                    r.category,
                    r.performance,
                    ex.text(before.detail),
                    int_to_date_fr(before.date),
                    before.place,
                    "",
                    f"meilleur que le record du classeur ({r.performance}) mais antérieur à sa date ({r.date_record}) : record du classeur à vérifier",
                    "",
                    "",
                ]
            )
    for ev in out.events:
        out.report.append(
            [
                "RELAIS BATTU",
                ev.event,
                SEX_LABELS[ev.sex],
                ev.category,
                "",
                ex.text(ev.detail),
                int_to_date_fr(ev.date),
                ev.place,
                "",
                f"ancien record : {ev.previous} ({ex.text(ev.previous_holder)}) ; nouveau temps : {ev.value:.2f} s",
                "",
                ev.source,
            ]
        )
    seen: set = set()
    for c in sorted(cands, key=lambda c: (c.value, c.date)):
        b = relay_base_event(c.event)
        if b not in relay_events or not c.category:
            continue
        k = (b, c.sex, c.category)
        if c.sex is None:
            comp = [
                r
                for r in rrec
                if relay_base_event(r.event) == b and r.category == c.category
            ]
            if comp and any(
                c.value < float(r.value_effective) - 1e-9
                for r in comp
                if (r.value or r.value_comp) and k not in seen
            ):
                seen.add(k)
                out.report.append(
                    [
                        "RELAIS A VERIFIER",
                        c.event,
                        "sexe indéterminé",
                        c.category,
                        "",
                        ex.text(c.detail),
                        int_to_date_fr(c.date),
                        c.place,
                        "",
                        "meilleur qu'un record existant mais le sexe de l'équipe n'est pas lisible dans SI-FFA",
                        "",
                        c.source,
                    ]
                )
        elif k not in keys and k not in seen and c.sex in SEX_LABELS:
            seen.add(k)
            out.report.append(
                [
                    "RELAIS SANS RECORD AU CLASSEUR",
                    c.event,
                    SEX_LABELS[c.sex],
                    c.category,
                    format_result(c.value, "s"),
                    ex.text(c.detail),
                    int_to_date_fr(c.date),
                    c.place,
                    "",
                    "meilleur temps connu dans les données pour cette catégorie : aucun record n'existe au classeur",
                    "",
                    c.source,
                ]
            )
    return out


def unverified_records_report(
    records: list[ClubRecord],
    exclusions: Exclusions | None = None,
    extra: Iterable[list] = (),
    relay_ok: Iterable[tuple] = (),
    periods: Sequence[tuple[int, str]] = (),
) -> list[list]:
    """Rows of the report of workbook records not confirmed by the SI-FFA history.

    Statuses: ``NON RETROUVE`` (individual record absent from the data),
    ``RELAIS NON RETROUVE`` and ``RELAIS NON VERIFIABLE``.  Rows are sorted by
    status, event, sex and category.  Columns: status, event, sex, category,
    performance, athlete, record date, place, period, comment, performance
    note, source PDF.

    Parameters
    ----------
    records : list of ClubRecord
    exclusions : Exclusions, optional
        Hides excluded athletes in the athlete column.
    extra : iterable of list
        Additional rows (e.g. :attr:`RelayAnalysis.report`).
    relay_ok : iterable of tuple
        Relay keys found in the data (confirmed or beaten), not reported.
    periods : sequence of (int, str)
        ``(first year, label)`` pairs naming the periods of the record dates,
        e.g. to tell the years before the data starts from the following ones.
        A record is labelled with the last period that starts on or before its
        year.  Without periods the *period* column is left empty.
    """
    bounds = sorted(periods)
    ex = exclusions or Exclusions(None, [])
    relay_ok = set(relay_ok)
    out = []
    for r in records:
        if not r.exists:
            continue
        if r.verification == "NON RETROUVE":
            status = "NON RETROUVE"
        elif (
            r.is_relay
            and not r.verification
            and r.sex in SEX_LABELS
            and r.relay_key not in relay_ok
        ):
            status = "RELAIS NON RETROUVE"
        elif r.is_relay and not r.verification and r.sex not in SEX_LABELS:
            status = "RELAIS NON VERIFIABLE"
        else:
            continue
        year = str(r.year or "")[:4]
        period = ""
        if year.isdigit():
            for start, label in bounds:
                if int(year) >= start:
                    period = label
        out.append(
            [
                status,
                r.event,
                SEX_LABELS.get(r.sex, r.sex),
                r.category,
                r.performance,
                ex.text(r.athlete or ""),
                r.date_record or "",
                r.place or "",
                period,
                r.comment or ("relais absent des données SI-FFA" if r.is_relay else ""),
                r.perf_note or "",
                r.source_pdf or "",
            ]
        )
    out += list(extra)
    out.sort(key=lambda x: (x[0], x[1].lower(), x[2], x[3]))
    return out
