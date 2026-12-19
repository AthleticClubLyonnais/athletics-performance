"""Demo data for the examples: a few fictitious athletes and club records.

``make_demo_data(folder)`` writes, inside *folder*:

* ``perfs/*.csv``      -- two SI-FFA style exports (the second one repeats a result),
* ``records.xlsx``     -- a club-records workbook (previous holders are anonymous),
* ``exclusions.txt``   -- the GDPR opt-out file (one licence per line).

The performances are modelled on French records (date, place and wind of the
original performances) but attributed to fictitious athletes (BRUNET Julien,
FONTAINE Sophie, MERCIER Camille, ROUSSEAU Antoine), as if they had been run for
the club.  Everything else is made up too: licence numbers, club, meeting name,
and two more fictional athletes (DURAND Alex, PETIT Lea) used for the GDPR
opt-out.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook

from athletics_performance.siffa import SIFFA_COLUMNS, SIFFA_NCOL

RECORD_COLUMNS = [
    "cle", "epreuve", "sexe", "categorie", "record_existe", "performance",
    "perf_num", "perf_num_comp", "athlete", "date_record", "annee", "lieu",
    "groupe", "unite", "meilleur_si", "relais", "mixte", "verification",
    "date_exacte", "perf_note", "source_pdf",
]  # fmt: skip


def _header() -> str:
    cols = list(SIFFA_COLUMNS)
    return ";".join([*cols, "LICENCE"])


def _line(
    date,
    event,
    perf,
    last,
    first,
    licence,
    birth,
    *,
    city,
    wind="",
    sex="M",
    code="100",
):
    c = [""] * SIFFA_NCOL
    c[1], c[2], c[4] = date, "Meeting de demonstration", city
    c[7], c[12], c[13], c[19] = "PI", code, event, perf
    c[26], c[30], c[31], c[32] = "E", wind, last, first
    c[34], c[35], c[36], c[37], c[39] = "SE", sex, birth, licence, "AC Exemple"
    return ";".join([*c, "ACE"])


def _record(key, event, sex, perf, value, holder, year, *, relay=0):
    return {
        "cle": key, "epreuve": event, "sexe": sex, "categorie": "SE",
        "record_existe": 1, "performance": perf, "perf_num": value,
        "athlete": holder, "date_record": str(year), "annee": year,
        "lieu": "Lyon", "groupe": "Courses", "unite": "s", "meilleur_si": "min",
        "relais": relay, "mixte": 0, "verification": "",
    }  # fmt: skip


def make_demo_data(folder: str | Path) -> dict[str, Path]:
    """Write the synthetic inputs in *folder* and return their paths."""
    folder = Path(folder)
    perfs = folder / "perfs"
    perfs.mkdir(parents=True, exist_ok=True)

    lines = [
        _line(
            "04/07/2015",
            "100m",
            "9''86",
            "BRUNET",
            "Julien",
            "5038216",
            "1992",
            city="SAINT-DENIS",
            wind="+1,3",
        ),
        _line(
            "19/08/1998",
            "100m",
            "10''73",
            "FONTAINE",
            "Sophie",
            "4817392",
            "1973",
            city="BUDAPEST",
            wind="+2,0",
            sex="F",
        ),
        _line(
            "02/07/1993",
            "200m",
            "21''99",
            "MERCIER",
            "Camille",
            "4261905",
            "1968",
            city="VILLENEUVE-D'ASCQ",
            wind="+1,1",
            sex="F",
            code="101",
        ),
        _line(
            "29/07/1996",
            "400m",
            "48''25",
            "MERCIER",
            "Camille",
            "4261905",
            "1968",
            city="ATLANTA",
            sex="F",
            code="102",
        ),
        _line(
            "29/08/2007",
            "400m",
            "44''46",
            "ROUSSEAU",
            "Antoine",
            "4590283",
            "1981",
            city="OSAKA",
            code="102",
        ),
        # fictional athletes: no record, and used for the GDPR opt-out
        _line(
            "06/12/2026",
            "100m",
            "11''02",
            "DURAND",
            "Alex",
            "3051288",
            "1998",
            city="LYON",
            wind="+0,4",
        ),
        _line(
            "13/12/2026",
            "100m",
            "12''45",
            "PETIT",
            "Lea",
            "3051299",
            "2001",
            city="LYON",
            wind="-0,2",
            sex="F",
        ),
    ]
    (perfs / "club.csv").write_text(
        "\n".join([_header(), *lines]) + "\n", encoding="utf-8"
    )
    # A second export (e.g. another section) repeating one result: it is de-duplicated.
    (perfs / "section.csv").write_text(
        "\n".join([_header(), lines[0]]) + "\n", encoding="utf-8"
    )

    book = Workbook()
    sheet = book.active
    sheet.title = "Records"
    sheet.append(RECORD_COLUMNS)
    for row in (
        _record(
            "100m-H-SE", "100m", "Homme", "10''55", 10.55, "ANCIEN RECORDMAN", 2012
        ),
        _record(
            "100m-F-SE", "100m", "Femme", "11''70", 11.70, "ANCIENNE RECORDWOMAN", 2010
        ),
        _record(
            "200m-F-SE", "200m", "Femme", "22''90", 22.90, "ANCIENNE RECORDWOMAN", 1990
        ),
        _record(
            "400m-H-SE", "400m", "Homme", "46''50", 46.50, "ANCIEN RECORDMAN", 2003
        ),
        _record(
            "400m-F-SE", "400m", "Femme", "50''80", 50.80, "ANCIENNE RECORDWOMAN", 1992
        ),
    ):
        sheet.append([row.get(c) for c in RECORD_COLUMNS])
    records = folder / "records.xlsx"
    book.save(records)

    exclusions = folder / "exclusions.txt"
    exclusions.write_text(
        "# one licence per line\n3051288\n3051299;supprimer\n", encoding="utf-8"
    )

    return {"perfs": perfs, "records": records, "exclusions": exclusions}
