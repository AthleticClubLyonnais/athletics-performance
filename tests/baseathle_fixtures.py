"""Fictitious pages laid out like athle.fr ``bases/liste.aspx?frmbase=resultats``."""

from __future__ import annotations

from html import escape

HEADER = (
    "Nom",
    "Epreuve",
    "Résultat",
    "Tour",
    "Infos",
    "Points",
    "Niveau",
    "Date",
    "Ville",
)

CLUB_HEADER = "AC EXEMPLE* | I-F | 075"

# name, event, result, round, info, points, level, date, city  (all fictitious)
PAGE_2026_1 = [
    (
        "FONTAINE Sophie",
        "5 Km Route / Elite F / TC",
        "3. 16'45'' (16'41'')",
        "",
        "SEF/99",
        "",
        "N3",
        "19/12",
        "Paris",
    ),
    (
        "BRUNET Julien",
        "5 Km Route / Elite M / TC",
        "40. 14'12'' (14'11'')",
        "",
        "SEM/01",
        "",
        "N3",
        "19/12",
        "Paris",
    ),
    (
        "MERCIER Camille",
        "Longueur - Salle / TCF",
        "1. 5m82",
        "Finale 1",
        "SEF/02",
        "960",
        "",
        "13/12",
        "Lyon",
    ),
    (
        "ROUSSEAU Antoine",
        "60m - Salle / TCM",
        "2. 7''02",
        "Finale 1",
        "SEM/98",
        "975",
        "R1",
        "13/12",
        "Lyon",
    ),
    (
        "DE LA SALLE Lou",
        "Hauteur - Salle / CA",
        "3. 1m55",
        "Concours",
        "CAF/11",
        "820",
        "D1",
        "13/12",
        "Lyon",
    ),
    (
        "PETIT Lea",
        "Hauteur - Salle / CA",
        "3. 1m55",
        "Concours",
        "CAF/11",
        "820",
        "D1",
        "13/12",
        "Lyon",
    ),
    (
        "ROUSSEAU Antoine",
        "Heptathlon - Salle / SEM",
        "5. 4 539 pts",
        "Résultats",
        "SEM/98",
        "",
        "N2",
        "06/12",
        "Lyon",
    ),
    (
        "",
        "4 X 200m / TCF",
        "5. 1'48''09",
        "Finale 1",
        "F/",
        "858",
        "",
        "06/12",
        "Saint Etienne",
    ),
    ("", "Relais TC / TCX", "8. 28'00''", "", "X/", "", "", "29/11", "Saint Priest"),
    (
        "FONTAINE Sophie",
        "100m / SEF",
        "1. 11''61 (-0.2) q",
        "Série 2",
        "SEF/99",
        "715",
        "R1",
        "22/11",
        "Lyon",
    ),
    (
        "MERCIER Camille",
        "100m Haies (84) / TCF",
        "NP (-1.2)",
        "Finale 1",
        "SEF/02",
        "",
        "",
        "22/11",
        "Lyon",
    ),
    (
        "DURAND Alex",
        "10 Km Route / 10km de la Ville",
        "613. 39'15'' (39'06'') qi",
        "",
        "SEM/01",
        "787",
        "IR3",
        "15/11",
        "Nantes",
    ),
    (
        "PETIT Lea",
        "Marathon / TCX",
        "7026. 4h22'23'' (4h17'10'')",
        "",
        "M4F/72",
        "",
        "D8",
        "15/11",
        "Florence",
    ),
    (
        "BRUNET Julien",
        "200m / SEM",
        "4. 22''31 (+1.4) (0.191)",
        "Série 2",
        "SEM/01",
        "1025",
        "N2",
        "15/11",
        "Albi",
    ),
]
PAGE_2026_2 = [
    (
        "ROUSSEAU Antoine",
        "Poids (7.26 kg) / SEM",
        "NM",
        "Finale",
        "SEM/98",
        "",
        "",
        "18/10",
        "Saint Etienne",
    ),
    (
        "FONTAINE Sophie",
        "800m Piste Courte (Penta",
        "5. 2'38''79",
        "Finale",
        "SEF/99",
        "587",
        "R4",
        "11/10",
        "Lyon",
    ),
    (
        "MERCIER Camille",
        "Longueur / SEF",
        "8. 5m21 (-1.6)",
        "Finale 2",
        "SEF/02",
        "13",
        "",
        "03/10",
        "Lyon",
    ),
]
PAGE_2025_1 = [
    (
        "BRUNET Julien",
        "60m - Salle / SEM",
        "1. 6''95",
        "Finale",
        "SEM/01",
        "1010",
        "N2",
        "20/12",
        "Lyon",
    ),
    (
        "FONTAINE Sophie",
        "Triple saut - Salle / SEF",
        "2. 11m80",
        "Finale",
        "SEF/99",
        "900",
        "R2",
        "14/12",
        "Lyon",
    ),
]


def render_page(rows, page=1, pages=1, total=None, season=2026, club="075901") -> str:
    """HTML of a results page with the structure of the real one."""
    total = len(rows) if total is None else total
    widget = (
        "<div class='selector bg-beige grid items-center'><div class='custom-select-wrapper'>"
        "<div class='custom-select text-small'><span class='select-text'>Dernièrement</span>"
        "<svg class='icon'><polyline points='0,0 5,5'/></svg></div>"
        "<div class='select-options'><div class='select-option text-small selected'>2026</div>"
        "<div class='select-option text-small'>2025</div></div></div>"
        f"<div class='mainheaders'>Page &gt; {page:03d}/{pages:03d} &lt;<br><br>{total} résultats</div></div>"
    )
    out = [
        "<html><body><table class='reveal-table base-table' id='ctnResultats'><tbody>",
        "<tr><td class='no-border-no-padding bg-background-grey'><div class='mainheaders heading-4'>"
        f"Résultats de votre recherche<br><span class='text-small'>Année : {season}, N°Club : {club}</span></div></td></tr>",
        f"<tr><td class='no-border-no-padding bg-background-grey'>{widget}</td></tr>",
        f"<tr><td class='no-border-no-padding bg-background-grey'><div class='headers text-normal'>{escape(CLUB_HEADER)}</div></td></tr>",
        "<tr>"
        + "".join(f"<th class='columnsCMP'><div>{h}</div></th>" for h in HEADER)
        + "<th class='desktop-tablet-d-none'></th></tr>",
    ]
    labels = ("Tour", "Infos", "Points", "Niveau", "Date", "Ville")
    for i, r in enumerate(rows):
        cls = "bg-background-light-grey clickable" if i % 2 else "clickable"
        cells = [
            f"<td><span class='viewProfile'>{escape(r[0]) or '&nbsp;'}</span></td>"
        ]
        cells += [f"<td>{escape(c) or '&nbsp;'}</td>" for c in r[1:]]
        out.append(
            f"<tr class='{cls}'>{''.join(cells)}"
            "<td class='weight-bold text-blue-button desktop-tablet-d-none'><i class='fa-solid fa-chevron-down'></i></td></tr>"
        )
        inner = "".join(
            f"<tr><th><div>{lab} :</div></th><td>{escape(r[j]) or '&nbsp;'}</td></tr>"
            for lab, j in zip(labels, (3, 4, 5, 6, 7, 8))
        )
        out.append(
            "<tr class='detail-row hide desktop-tablet-d-none'><td><table class='detail-inner-table'>"
            f"<tbody>{inner}</tbody></table></td></tr>"
        )
    out.append("</tbody></table></body></html>")
    return "\n".join(out)


def fake_site(seasons=None):
    """A ``fetcher(url) -> html`` serving the fictitious pages above."""
    import re

    pages = seasons or {
        (2026, 0): render_page(PAGE_2026_1, 1, 2, 17),
        (2026, 1): render_page(PAGE_2026_2, 2, 2, 17),
        (2025, 0): render_page(PAGE_2025_1, 1, 1, 2, season=2025),
    }
    calls: list[str] = []

    def fetch(url: str) -> str:
        calls.append(url)
        season = int(re.search(r"frmsaison=(\d+)", url).group(1))
        pos = int(re.search(r"frmposition=(\d+)", url).group(1))
        return pages.get((season, pos), render_page([], 1, 1, 0, season=season))

    fetch.calls = calls  # type: ignore[attr-defined]
    return fetch
