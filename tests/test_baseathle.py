"""Tests of the athle.fr "base" reader (fictitious pages, no network)."""

import datetime
from pathlib import Path

import pytest

from athletics_performance import (
    BaseAthleQuery,
    Diagnostics,
    build_club_results,
    fetch_base_athle,
    months_ago,
    parse_base_athle_page,
    read_siffa_exports,
    to_siffa_rows,
    write_siffa_csv,
)
from athletics_performance.baseathle import (
    SIFFA_NCOL,
    parse_base_athle_line,
    parse_base_athle_result,
    split_name,
)

from .baseathle_fixtures import PAGE_2026_1, fake_site, render_page

FIXTURES = Path(__file__).parent / "fixtures" / "athle_fr"


def page1():
    return parse_base_athle_page(
        (FIXTURES / "base_resultats_2026_p1.html").read_text("utf-8")
    )


class TestUrl:
    def test_all_parameters(self):
        q = BaseAthleQuery(season=2026, club="075901", last_name="DUPONT")
        url = q.url(3)
        for part in (
            "frmbase=resultats",
            "frmsaison=2026",
            "frmclub=075901",
            "frmnom=DUPONT",
            "frmposition=3",
            "frmlicence=&",
        ):
            assert part in url

    def test_club_is_a_parameter(self):
        assert "frmclub=012345" in BaseAthleQuery(2025, "012345").url()


class TestPage:
    def test_paging_and_club_header(self):
        p = page1()
        assert (p.page, p.pages, p.total) == (1, 2, 17)
        assert len(p.lines) == len(PAGE_2026_1)  # detail rows are not lines
        assert p.lines[0].club_label == "AC EXEMPLE"
        assert (p.lines[0].league, p.lines[0].department) == ("I-F", "075")

    def test_cells_and_empty_cells(self):
        line = page1().lines[7]  # a relay: empty name
        assert line.cells[0] == "" and line.cells[1] == "4 X 200m / TCF"
        assert len(line.cells) == 9

    def test_page_without_table(self):
        p = parse_base_athle_page("<html><body>rien</body></html>")
        assert p.lines == () and p.pages == 1


@pytest.mark.parametrize(
    "text, expected",
    [
        ("40. 14'12'' (14'11'')", (40, "14'12''", "14'11''", "", "", "")),
        ("14. 5m73 (+0.4)", (14, "5m73", "", "+0.4", "", "")),
        ("4. 22''31 (+1.4) (0.191)", (4, "22''31", "", "+1.4", "0.191", "")),
        ("1. 11''61 (-0.2) q", (1, "11''61", "", "-0.2", "", "")),
        ("NP (-1.2)", (None, "", "", "-1.2", "", "NP")),
        ("NM", (None, "", "", "", "", "NM")),
        ("8'00''", (None, "8'00''", "", "", "", "")),
        ("12. 3 884 pts", (12, "3 884 pts", "", "", "", "")),
        ("613. 39'15'' (39'06'') qi", (613, "39'15''", "39'06''", "", "", "")),
        ("7026. 4h22'23'' (4h17'10'')", (7026, "4h22'23''", "4h17'10''", "", "", "")),
        ("14. 113k900m", (14, "113km900m", "", "", "", "")),
        ("4. 7''63 (0.182) q", (4, "7''63", "", "", "0.182", "")),
        ("DQ (-1.8)", (None, "", "", "-1.8", "", "DQ")),
        ("NC (NC)", (None, "", "", "", "", "NC")),
        ("46. 9'30 (9'30)", (46, "9'30", "9'30", "", "", "")),
        ("3. 8''68 (0.155) Q", (3, "8''68", "", "", "0.155", "")),
    ],
)
def test_result_cell(text, expected):
    p = parse_base_athle_result(text)
    assert (p.place, p.text, p.real_text, p.wind, p.reaction, p.status) == expected


def test_result_flags():
    assert parse_base_athle_result("613. 39'15'' qi").flag == "qi"
    assert parse_base_athle_result("8. 2m52 (NC)").not_counted
    assert parse_base_athle_result("1. 13''86 Q").flag == "Q"


@pytest.mark.parametrize(
    "full, expected",
    [
        ("BOUCARD Matis", ("BOUCARD", "Matis")),
        ("DE LA GARDE DE SAIGN Bosco", ("DE LA GARDE DE SAIGN", "Bosco")),
        ("VIEMONT D ANJOU Victoire", ("VIEMONT D ANJOU", "Victoire")),
        ("DUPONT ANNA", ("DUPONT", "ANNA")),
        ("SOLO", ("SOLO", "")),
        ("", ("", "")),
    ],
)
def test_split_name(full, expected):
    assert split_name(full) == expected


class TestLine:
    def test_individual(self):
        r = parse_base_athle_line(page1().lines[1], 2026)
        assert r.date == datetime.date(2026, 12, 19)
        assert (r.last_name, r.first_name) == ("BRUNET", "Julien")
        assert r.event == "5 Km Route" and r.category_label == "Elite M / TC"
        assert (r.category, r.sex, r.birth_year) == ("SE", "M", "2001")
        assert r.perf.place == 40 and not r.is_relay

    def test_master_category_and_old_birth_year(self):
        r = parse_base_athle_line(page1().lines[12], 2026)
        assert (r.category, r.sex, r.birth_year) == ("M4", "F", "1972")

    def test_relay(self):
        r = parse_base_athle_line(page1().lines[7], 2026)
        assert r.is_relay and r.sex == "F" and r.category == "" and r.birth_year == ""
        assert r.athlete_name == ""

    def test_bad_dates_are_skipped(self):
        cells = list(PAGE_2026_1[0])
        cells[7] = "??"
        assert parse_base_athle_line(cells, 2026) is None
        cells[7] = "29/02"
        assert parse_base_athle_line(cells, 2026) is None
        assert parse_base_athle_line(cells, 2028) is not None


class TestSiffaLayout:
    def rows(self):
        p = page1()
        res = [parse_base_athle_line(line, 2026) for line in p.lines]
        return to_siffa_rows(res, club_id="075901")

    def test_row_shape_and_columns(self):
        rows = self.rows()
        assert all(len(r) == SIFFA_NCOL + 2 for r in rows)
        r = rows[9]  # 100m of FONTAINE Sophie
        assert r[1] == "22/11/2026" and r[13] == "100m / SEF" and r[19] == "11''61"
        assert r[18] == "1" and r[30] == "-0,2" and r[25] == "q"
        assert (r[31], r[32], r[34], r[35], r[36]) == (
            "FONTAINE",
            "Sophie",
            "SE",
            "F",
            "1999",
        )
        assert r[38] == "075901" and r[39] == "AC EXEMPLE" and r[77] == ""

    def test_real_time_and_status(self):
        rows = self.rows()
        assert rows[1][19] == "14'12''" and rows[1][23] == "14'11''"
        assert rows[10][19] == "NP"  # no result: the status is kept

    def test_families(self):
        fam = {r[13].split(" / ")[0]: r[7] for r in self.rows()}
        assert fam["Longueur - Salle"] == "SA"
        assert fam["5 Km Route"] == fam["Marathon"] == "HS"
        assert fam["100m"] == "PI"

    def test_feeds_build_club_results(self):
        rows = self.rows()
        hist = build_club_results(
            rows, ["100m", "Longueur - Salle", "60m - Salle", "5 Km Route"]
        )
        found = {(r.event, r.last_name, r.value) for r in hist.results}
        assert ("100m", "FONTAINE", 11.61) in found
        assert ("Longueur - Salle", "MERCIER", 5.82) in found
        assert ("5 Km Route", "BRUNET", 14 * 60 + 11) in found  # real time preferred
        assert any(r.indoor for r in hist.results)

    def test_relays_are_not_individual_results(self):
        hist = build_club_results(self.rows(), ["100m"])
        assert all(not r.last_name == "" for r in hist.results)
        assert sum(hist.unrecognized_relays.values()) >= 1

    def test_ties_are_not_removed_as_duplicates(self):
        rows = self.rows()  # two athletes, same place and height in Hauteur - Salle
        hist = build_club_results(rows, ["Hauteur - Salle"])
        jump = [r.last_name for r in hist.results if r.event == "Hauteur - Salle"]
        assert sorted(jump) == ["DE LA SALLE", "PETIT"]

    def test_csv_round_trip(self, tmp_path):
        p = page1()
        res = [parse_base_athle_line(line, 2026) for line in p.lines]
        n = write_siffa_csv(
            res, str(tmp_path / "base.csv"), club_id="075901", origin="ACE"
        )
        assert n == len(res)
        diag = Diagnostics(echo=False)
        rows = read_siffa_exports(str(tmp_path), diag)
        assert len(rows) == n and rows[0][77] == "ACE"
        assert rows[1][19] == "14'12''" and rows[9][31] == "FONTAINE"


class TestFetch:
    def fetch(self, **kw):
        site = fake_site()
        h = fetch_base_athle("075901", fetcher=site, pause=0, **kw)
        return h, site

    def test_whole_season_reads_every_page(self):
        h, site = self.fetch(
            since=datetime.date(2026, 1, 1), until=datetime.date(2026, 12, 31)
        )
        assert h.pages_read == 2 and len(h.results) == 17
        assert [r.date for r in h.results] == sorted(
            (r.date for r in h.results), reverse=True
        )

    def test_stops_when_since_is_passed(self):
        h, site = self.fetch(
            since=datetime.date(2026, 11, 20), until=datetime.date(2026, 12, 31)
        )
        # the oldest line of page 1 (15/11) is older than `since`: page 2 is not read
        assert h.pages_read == 1 and len(site.calls) == 1
        assert min(r.date for r in h.results) == datetime.date(2026, 11, 22)
        assert len(h.results) == 11

    def test_until_filters_recent_lines(self):
        h, _ = self.fetch(
            since=datetime.date(2026, 11, 1), until=datetime.date(2026, 12, 6)
        )
        assert max(r.date for r in h.results) == datetime.date(2026, 12, 6)

    def test_period_over_new_year_reads_two_seasons(self):
        h, site = self.fetch(
            since=datetime.date(2025, 12, 10), until=datetime.date(2026, 1, 15)
        )
        assert {r.date.year for r in h.results} == {
            2025
        }  # nothing in January 2026 here
        assert {int(u.split("frmsaison=")[1][:4]) for u in site.calls} == {2025, 2026}

    def test_last_months(self):
        today = datetime.date(2026, 12, 19)
        h, _ = self.fetch(since=months_ago(1, today), until=today)
        assert {r.date.month for r in h.results} == {11, 12}

    def test_max_pages(self):
        h, _ = self.fetch(
            since=datetime.date(2026, 1, 1),
            until=datetime.date(2026, 12, 31),
            max_pages=1,
        )
        assert h.pages_read == 1

    def test_unreadable_dates_are_counted(self):
        rows = [("X Y", "100m", "1. 12''00", "", "SEM/00", "", "", "??", "Lyon")]
        site = fake_site({(2026, 0): render_page(rows)})
        h = fetch_base_athle(
            "075901",
            datetime.date(2026, 1, 1),
            datetime.date(2026, 12, 31),
            fetcher=site,
            pause=0,
        )
        assert h.unreadable == 1 and h.results == []

    def test_filters_are_forwarded(self):
        site = fake_site()
        fetch_base_athle(
            "075901",
            datetime.date(2026, 12, 1),
            datetime.date(2026, 12, 31),
            fetcher=site,
            pause=0,
            last_name="BRUNET",
        )
        assert "frmnom=BRUNET" in site.calls[0]


@pytest.mark.network
def test_live_page_has_the_expected_structure():
    """Downloads one real page: checks that athle.fr still has the layout parsed here."""
    from athletics_performance.baseathle import http_fetcher

    year = datetime.date.today().year
    page = parse_base_athle_page(http_fetcher()(BaseAthleQuery(year, "069106").url()))
    assert page.total > 0 and page.lines
    res = [parse_base_athle_line(line, year) for line in page.lines]
    assert all(r is not None for r in res)
    dates = [r.date for r in res]
    assert dates == sorted(dates, reverse=True)  # most recent first
