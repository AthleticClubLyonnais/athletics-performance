"""Results typed by hand when SI-FFA does not (yet) contain them.

The file is a ``;``-separated CSV (UTF-8 or cp1252, ``#`` starts a comment line)::

    type;epreuve;sexe;categorie;performance;date;lieu;licence;nom;prenom;annee_naissance;vent;relayeurs;commentaire

``type`` is ``individuelle`` or ``relais``; ``epreuve`` must be the exact name
of an event of the records workbook.  A line whose result later appears in
SI-FFA is ignored automatically.
"""

from __future__ import annotations

import datetime
import difflib
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from .club_records import RelayResult
from .diagnostics import Diagnostics
from .formatting import date_fr_to_int, normalize_label
from .rules import AGE_CATEGORIES, MASTERS_CATEGORIES, normalize_sex
from .siffa import ClubResult, parse_siffa_value

MANUAL_REQUIRED_COLUMNS = (
    "type",
    "epreuve",
    "sexe",
    "categorie",
    "performance",
    "date",
)

_CATEGORIES_OK = list(AGE_CATEGORIES) + list(MASTERS_CATEGORIES)  # EA..SE, M0..M7


@dataclass
class ManualEntries:
    """Parsed manual file.

    Attributes
    ----------
    results : list of ClubResult
        Individual results (``source == "manuel"``).
    relays : list of RelayResult
        Relay results.
    duplicates : int
        Individual lines ignored because SI-FFA already holds them.
    """

    results: list[ClubResult] = field(default_factory=list)
    relays: list[RelayResult] = field(default_factory=list)
    duplicates: int = 0


def read_manual_entries(
    path: str | None,
    events: list[str],
    units: dict[str, str],
    history: Iterable[ClubResult],
    diagnostics: Diagnostics | None = None,
) -> ManualEntries:
    """Read the manual results file.

    Parameters
    ----------
    path : str or None
        Manual file; ``None`` or a missing file gives an empty result.
    events : list of str
        Event labels of the records workbook.
    units : dict
        ``event -> unit`` (``"s"``, ``"m"``, ``"pts"``) from the workbook.
    history : iterable of ClubResult
        SI-FFA history: used to complete names from a known licence and to
        ignore results SI-FFA already holds.
    diagnostics : Diagnostics, optional
        Receives one error per invalid line (the line is skipped).

    Returns
    -------
    ManualEntries
    """
    diag = diagnostics or Diagnostics(echo=False)
    if not path or not os.path.exists(path):
        return ManualEntries()
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    lines = [
        (i + 1, ln)
        for i, ln in enumerate(re.split(r"\r?\n", text))
        if ln.strip() and not ln.lstrip().startswith("#")
    ]
    if not lines:
        return ManualEntries()
    header = [x.strip().lower() for x in lines[0][1].split(";")]
    if any(c not in header for c in MANUAL_REQUIRED_COLUMNS):
        diag.error(
            "performances_manuelles : colonnes obligatoires absentes "
            f"({', '.join(c for c in MANUAL_REQUIRED_COLUMNS if c not in header)}) ; "
            "en-tête attendu : type;epreuve;sexe;categorie;performance;date;lieu;licence;nom;prenom;annee_naissance;vent;relayeurs;commentaire"
        )
        return ManualEntries()
    history = list(history)
    rev = {normalize_label(e): e for e in events}
    known: dict[str, tuple[str, str]] = {}
    for h in history:
        if h.licence and h.licence not in known:
            known[h.licence] = (h.last_name, h.first_name)
    existing = {
        (h.athlete_key, h.event, h.date_fr, round(h.value, 2))
        for h in history
        if not h.is_relay
    }
    out = ManualEntries()
    for n, line in lines[1:]:
        cells = line.split(";")
        cells += [""] * (len(header) - len(cells))
        d = {k: v.strip() for k, v in zip(header, cells)}

        def err(msg: str, n=n) -> None:
            diag.error(f"performances_manuelles ligne {n} : {msg}")

        kind = d["type"].lower()
        kind = (
            "relais"
            if kind.startswith("r")
            else "indiv"
            if kind.startswith("i")
            else ""
        )
        if not kind:
            err("type doit être « individuelle » ou « relais »")
            continue
        ev = rev.get(normalize_label(d["epreuve"]))
        if not ev:
            close = difflib.get_close_matches(d["epreuve"], events, n=3, cutoff=0.5)
            err(
                f"épreuve « {d['epreuve']} » inconnue du classeur"
                + (f" (proche : {', '.join(close)})" if close else "")
            )
            continue
        sx = normalize_sex(d["sexe"])
        if sx is None or (sx == "X" and kind == "indiv"):
            err("sexe doit être Homme, Femme (ou Mixte pour un relais)")
            continue
        cat = d["categorie"].upper()
        if cat not in _CATEGORIES_OK + ["VE"]:
            err(
                f"catégorie « {d['categorie']} » invalide (BE, MI, CA, JU, ES, SE, M0 à M7)"
            )
            continue
        if kind == "indiv" and cat == "VE":
            err("catégorie VE réservée aux relais : utiliser M0 à M7")
            continue
        v = parse_siffa_value(d["performance"])
        if v[0] is None:
            err(
                f"performance « {d['performance']} » illisible (ex. 12''34, 1'02''34, 1h14'35'', 7m45)"
            )
            continue
        try:
            when = datetime.datetime.strptime(d["date"], "%d/%m/%Y").date()  # noqa: DTZ007
        except ValueError:
            err(f"date « {d['date']} » invalide (JJ/MM/AAAA)")
            continue
        date_fr = when.strftime("%d/%m/%Y")
        place = d.get("lieu", "")
        if kind == "relais":
            if not d.get("relayeurs"):
                err("relayeurs obligatoires pour un relais")
                continue
            out.relays.append(
                RelayResult(
                    event=ev,
                    value=v[0],
                    date=date_fr_to_int(date_fr),
                    place=place,
                    detail=d["relayeurs"],
                    category=cat,
                    sex=sx,
                    source="saisie manuelle",
                )
            )
            continue
        lic = re.sub(r"\D", "", d.get("licence", ""))
        last, first = d.get("nom", ""), d.get("prenom", "")
        if lic in known and not (last and first):
            last, first = known[lic]
        if not (last and first):
            err("nom et prénom obligatoires (ou licence déjà connue dans les données)")
            continue
        if ev not in units:
            err(f"épreuve « {ev} » sans unité dans le classeur")
            continue
        if (lic or last + first, ev, date_fr, round(v[0], 2)) in existing:
            out.duplicates += 1
            continue
        out.results.append(
            ClubResult(
                event=ev,
                indoor=bool(re.search(r"salle|piste courte", ev, re.IGNORECASE)),
                sex=sx,
                category=cat,
                category_override=cat,
                birth_year=d.get("annee_naissance", ""),
                value=v[0],
                value_raw=v[0],
                perf_text=d["performance"],
                perf_text_raw=d["performance"],
                date=when,
                city=place,
                competition="Saisie manuelle",
                last_name=last,
                first_name=first,
                licence=lic,
                wind=d.get("vent", ""),
                timing="E",
                source="manuel",
            )
        )
    diag.info(
        f"     saisie manuelle : {len(out.results)} performance(s) individuelle(s), {len(out.relays)} relais"
        + (
            f", {out.duplicates} déjà présente(s) dans SI-FFA (ignorée(s))"
            if out.duplicates
            else ""
        )
    )
    return out
