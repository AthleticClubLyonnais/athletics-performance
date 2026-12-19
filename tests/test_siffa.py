"""Tests for SI-FFA export reading, performance parsing and event attachment."""

import datetime

import pytest

from athletics_performance.diagnostics import Diagnostics
from athletics_performance.siffa import (
    ClubSections,
    ClubResult,
    build_club_results,
    parse_siffa_value,
    read_siffa_exports,
)

from .siffa_fixtures import siffa_header, siffa_line, write_export

EVENTS = ["100m", "Longueur", "Poids (4 kg)", "Heptathlon", "4 X 100m", "10 Km Route"]


class TestParseValue:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("11''50", (11.5, "s")),
            ("1'02''34", (62.34, "s")),
            ("1h14'35''", (4475, "s")),
            ("1h14'35''50", (4475.5, "s")),
            ("h14'35''20", (875.2, "s")),
            ("'12''34", (12.34, "s")),
            ("7m45", (7.45, "m")),
            ("12m05", (12.05, "m")),
            ("10km500m", (10500.0, "m")),
            ("4 539 pts", (4539.0, "pts")),
            ("", (None, "")),
            ("abc", (None, "")),
        ],
    )
    def test_parse(self, text, expected):
        assert parse_siffa_value(text) == expected


class TestReadExports:
    def test_reads_rows_and_appends_source_and_origin(self, tmp_path):
        write_export(
            tmp_path, "2026-2027_club", [siffa_line(), siffa_line(last="MARTIN")]
        )
        diag = Diagnostics(echo=False)
        rows = read_siffa_exports(str(tmp_path), diag)
        assert diag.ok and len(rows) == 2
        assert rows[0][76] == "2026-2027_club"
        assert rows[0][77] == "ACE"

    def test_origin_deduced_from_club_number_when_licence_column_is_missing(
        self, tmp_path
    ):
        sections = ClubSections(numbers={"075902": "NORD", "075903": "SUD"})

        def line(number, licence="1"):
            c = siffa_line(with_licence=False).split(";")
            c[37] = licence
            c[38] = number
            c[39] = ""
            return ";".join(c)

        write_export(
            tmp_path,
            "2019-2020_club",
            [line("075902", "1"), line("075901", "2"), line("999999", "3")],
            with_licence=False,
        )
        rows = read_siffa_exports(str(tmp_path), Diagnostics(echo=False), sections)
        assert [r[77] for r in rows] == ["NORD", "", ""]
        # without clues nothing is deduced
        plain = read_siffa_exports(str(tmp_path), Diagnostics(echo=False))
        assert [r[77] for r in plain] == ["", "", ""]

    def test_origin_deduced_from_club_label(self, tmp_path):
        sections = ClubSections(label_words=(("OUEST", "OUEST"),))
        c = siffa_line(with_licence=False).split(";")
        c[38], c[39] = "075901", "Ace - S/l Athletic Club Ouest"
        write_export(tmp_path, "2019-2020_club", [";".join(c)], with_licence=False)
        rows = read_siffa_exports(str(tmp_path), Diagnostics(echo=False), sections)
        assert rows[0][77] == "OUEST"

    def test_umbrella_number_takes_the_section_of_the_same_licence(self, tmp_path):
        def line(number, licence):
            c = siffa_line(with_licence=False).split(";")
            c[37] = licence
            c[38] = number
            c[39] = "Ace - S/l  Athletic Clu"
            return ";".join(c)

        write_export(
            tmp_path,
            "2019-2020_club",
            [line("075902", "7"), line("75901", "7"), line("75901", "8")],
            with_licence=False,
        )
        sections = ClubSections(numbers={"075902": "NORD"})
        rows = read_siffa_exports(str(tmp_path), Diagnostics(echo=False), sections)
        assert [r[77] for r in rows] == ["NORD", "NORD", ""]

    def test_no_csv_is_an_error(self, tmp_path):
        diag = Diagnostics(echo=False)
        assert read_siffa_exports(str(tmp_path), diag) == []
        assert not diag.ok

    def test_wrong_header_is_an_error(self, tmp_path):
        (tmp_path / "bad.csv").write_text("A;B;C\n1;2;3\n", encoding="utf-8")
        diag = Diagnostics(echo=False)
        assert read_siffa_exports(str(tmp_path), diag) == []
        assert "colonnes obligatoires absentes" in diag.errors[0]
        for name in ("DATE_COMPET", "NOM_EPREUVE", "PERF_FORMATEE", "NOM", "PRENOM"):
            assert name in diag.errors[0]

    @pytest.mark.parametrize(
        "required", ["DATE_COMPET", "NOM_EPREUVE", "PERF_FORMATEE", "NOM", "PRENOM"]
    )
    def test_each_required_column_is_enforced(self, tmp_path, required):
        header = siffa_header().replace(f";{required};", ";RENOMMEE;")
        (tmp_path / "x.csv").write_text(
            header + "\n" + siffa_line() + "\n", encoding="utf-8"
        )
        diag = Diagnostics(echo=False)
        assert read_siffa_exports(str(tmp_path), diag) == []
        assert required in diag.errors[0]

    def test_columns_are_found_by_name_not_position(self, tmp_path):
        # shuffle the columns of header and line the same way
        header = siffa_header().split(";")
        line = siffa_line().split(";")
        order = list(range(len(header)))[::-1]
        (tmp_path / "x.csv").write_text(
            ";".join(header[i] for i in order)
            + "\n"
            + ";".join(line[i] for i in order)
            + "\n",
            encoding="utf-8",
        )
        diag = Diagnostics(echo=False)
        rows = read_siffa_exports(str(tmp_path), diag)
        assert diag.ok and len(rows) == 1
        history = build_club_results(rows)
        assert history.results[0].event == "100m"
        assert history.results[0].perf_text == "11''50"

    def test_unknown_columns_are_ignored(self, tmp_path):
        (tmp_path / "x.csv").write_text(
            siffa_header() + ";MA_COLONNE\n" + siffa_line() + ";valeur\n",
            encoding="utf-8",
        )
        diag = Diagnostics(echo=False)
        assert len(read_siffa_exports(str(tmp_path), diag)) == 1
        assert diag.ok

    def test_missing_recommended_column_is_a_warning(self, tmp_path):
        header = siffa_header().split(";")
        i = header.index("ANNEE_NAISSANCE")
        line = siffa_line().split(";")
        del header[i], line[i]
        (tmp_path / "x.csv").write_text(
            ";".join(header) + "\n" + ";".join(line) + "\n", encoding="utf-8"
        )
        diag = Diagnostics(echo=False)
        rows = read_siffa_exports(str(tmp_path), diag)
        assert len(rows) == 1 and diag.ok
        assert "ANNEE_NAISSANCE" in diag.warnings[0]
        assert build_club_results(rows).results[0].birth_year == ""

    def test_export_without_licence_column(self, tmp_path):
        write_export(
            tmp_path, "a", [siffa_line(with_licence=False)], with_licence=False
        )
        rows = read_siffa_exports(str(tmp_path))
        assert rows[0][77] == ""

    def test_stray_semicolon_in_essai_is_repaired(self, tmp_path):
        parts = siffa_line().split(";")
        parts[24] = "6m01 ; 6m10"  # a ';' inside the ESSAI column adds one column
        line = ";".join(parts[:24] + ["6m01", "6m10"] + parts[25:])
        write_export(tmp_path, "a", [line])
        rows = read_siffa_exports(str(tmp_path))
        assert len(rows) == 1 and rows[0][24] == "6m01 , 6m10"

    def test_non_date_lines_are_skipped(self, tmp_path):
        write_export(tmp_path, "a", [siffa_line(date="TOTAL"), siffa_line()])
        assert len(read_siffa_exports(str(tmp_path))) == 1

    def test_cp1252_files_are_decoded(self, tmp_path):
        text = siffa_header() + "\n" + siffa_line(city="MÂCON") + "\n"
        (tmp_path / "a.csv").write_bytes(text.encode("cp1252"))
        assert read_siffa_exports(str(tmp_path))[0][4] == "MÂCON"


def results_from(tmp_path, lines, events=EVENTS):
    write_export(tmp_path, "a", lines)
    rows = read_siffa_exports(str(tmp_path))
    return build_club_results(rows, events, Diagnostics(echo=False))


class TestBuildClubResults:
    def test_individual_result(self, tmp_path):
        h = results_from(tmp_path, [siffa_line()])
        (r,) = h.results
        assert isinstance(r, ClubResult)
        assert (r.event, r.sex, r.category, r.value) == ("100m", "F", "SE", 11.5)
        assert r.date == datetime.date(2026, 12, 6)
        assert r.date_int == 20261206 and r.date_fr == "06/12/2026"
        assert r.athlete_key == "1234567" and r.origin_club == "ACE"
        assert not r.is_relay and not r.indoor

    def test_electronic_time_adjusted_from_perf_ajus(self, tmp_path):
        h = results_from(tmp_path, [siffa_line(perf="11''5", adj="00001149")])
        assert h.results[0].value == pytest.approx(11.49)

    def test_indoor_family_marks_indoor_events(self, tmp_path):
        h = results_from(
            tmp_path,
            [
                siffa_line(
                    family="SA", event="Poids (4 kg) - Salle", perf="9m50", code="400"
                )
            ],
            ["Poids (4 kg) - Salle"],
        )
        assert h.results[0].indoor

    def test_duplicates_between_files_are_removed(self, tmp_path):
        write_export(tmp_path, "a", [siffa_line()])
        write_export(tmp_path, "b", [siffa_line()])
        h = build_club_results(read_siffa_exports(str(tmp_path)), EVENTS)
        assert len(h.results) == 1 and h.duplicates_removed == 1

    def test_unknown_event_is_counted_not_attached(self, tmp_path):
        h = results_from(
            tmp_path,
            [
                siffa_line(
                    event="Trail du Beaujolais",
                    family="HS",
                    code="900",
                    perf="1h30'00''",
                )
            ],
        )
        assert h.results == []
        assert h.unrecognized["Trail du Beaujolais"] == 1

    def test_kids_athletics_and_cross_are_silently_ignored(self, tmp_path):
        h = results_from(
            tmp_path,
            [
                siffa_line(event="Kids Athletics", perf="5''00"),
                siffa_line(event="Cross Court", family="CR", perf="10'00''"),
            ],
        )
        assert h.results == [] and not h.unrecognized

    def test_unreadable_performance_is_dropped(self, tmp_path):
        h = results_from(tmp_path, [siffa_line(perf="DNS")])
        assert h.results == []

    def test_road_race_attached_by_code(self, tmp_path):
        lines = [
            siffa_line(family="HS", code="900", event="10 Km Route", perf="38'10''"),
            siffa_line(
                family="HS",
                code="900",
                event="10 km de Lyon",
                perf="39'10''",
                last="MARTIN",
            ),
        ]
        h = results_from(tmp_path, lines)
        assert [r.event for r in h.results] == ["10 Km Route", "10 Km Route"]

    def test_relay_line(self, tmp_path):
        h = results_from(
            tmp_path,
            [
                siffa_line(
                    event="4 X 100m",
                    perf="48''00",
                    relay_detail="A (SEF/95), B (SEF/96)",
                    relay_cat="SE",
                )
            ],
        )
        (r,) = h.results
        assert r.is_relay and r.relay_category == "SE"

    def test_unknown_relay_is_counted_apart(self, tmp_path):
        h = results_from(
            tmp_path, [siffa_line(event="Relais fantaisie", relay_detail="A (SEF/95)")]
        )
        assert h.unrecognized_relays["Relais fantaisie"] == 1 and not h.unrecognized

    def test_combined_event_total_points(self, tmp_path):
        h = results_from(
            tmp_path, [siffa_line(event="Heptathlon", perf="4 539 pts", code="777")]
        )
        (r,) = h.results
        assert r.event == "Heptathlon" and r.unit == "pts"
        with pytest.raises(ValueError):
            r.to_performance()

    def test_points_and_level_are_kept(self, tmp_path):
        h = results_from(tmp_path, [siffa_line(points="812", level="r3")])
        assert h.results[0].points == "812" and h.results[0].level == "R3"


class TestToPerformance:
    def test_converts_to_performance(self, tmp_path):
        h = results_from(tmp_path, [siffa_line()])
        p = h.results[0].to_performance()
        assert p.athlete_id == "1234567" and p.event_id == "100m"
        assert p.unit == "s" and p.result_value == 11.5 and p.yos == 2027
        assert p.venue == "LYON" and p.club_id_snapshot == "ACE"

    def test_distance(self, tmp_path):
        h = results_from(
            tmp_path, [siffa_line(event="Longueur", perf="5m80", code="300")]
        )
        p = h.results[0].to_performance(event_id="LJ")
        assert p.unit == "m" and p.measurement == "distance" and p.event_id == "LJ"

    def test_with_category_returns_a_copy(self, tmp_path):
        r = results_from(tmp_path, [siffa_line()]).results[0]
        r2 = r.with_category("M2")
        assert r.category_override == "" and r2.category_override == "M2"


class TestEventMatching:
    """Fall-back strategies used to attach a SI-FFA label to a registry event."""

    REGISTRY = [
        "Longueur",
        "Longueur - Salle",
        "60m Haies - Piste Courte",
        "Poids (7.26 kg)",
        "Triple saut - Salle",
        "Marteau (7.26 kg)",
        "5 000m Marche Piste Courte",
        "1 500m",
    ]

    def one(self, tmp_path, **line):
        h = results_from(tmp_path, [siffa_line(**line)], self.REGISTRY)
        return h.results[0].event if h.results else None

    def test_alias_table(self, tmp_path):
        assert self.one(tmp_path, event="Poids(7kg)", perf="12m00") == "Poids (7.26 kg)"
        assert (
            self.one(
                tmp_path, event="Triple-Salle", family="SA", perf="12m00", code="400"
            )
            == "Triple saut - Salle"
        )

    def test_salle_suffix_maps_to_piste_courte(self, tmp_path):
        assert (
            self.one(
                tmp_path,
                event="5 000m Marche-Salle",
                family="SA",
                perf="25'00''",
                code="400",
            )
            == "5 000m Marche Piste Courte"
        )

    def test_category_suffix_is_tolerated(self, tmp_path):
        # SI-FFA appends the age category to some labels ("1 500m Mas.")
        assert self.one(tmp_path, event="1 500m Mas.", perf="4'10''") == "1 500m"

    def test_indoor_height_label_with_short_suffix(self, tmp_path):
        assert (
            self.one(
                tmp_path,
                event="Longueur - Salle - Mas",
                family="SA",
                perf="6m10",
                code="400",
            )
            == "Longueur - Salle"
        )

    def test_unknown_label_is_not_guessed(self, tmp_path):
        assert self.one(tmp_path, event="Lancer de bûche", perf="5m00") is None


class TestStandardEvents:
    def test_default_reference_list_needs_no_workbook(self, tmp_path):
        write_export(tmp_path, "club", [siffa_line()])
        rows = read_siffa_exports(str(tmp_path))
        history = build_club_results(rows)
        assert [r.event for r in history.results] == ["100m"]

    def test_default_list_is_exposed_and_free_of_combined_events(self):
        from athletics_performance import STANDARD_EVENTS

        assert "100m" in STANDARD_EVENTS and "Longueur" in STANDARD_EVENTS
        assert not any("thlon" in e.lower() for e in STANDARD_EVENTS)


def test_ties_of_different_athletes_are_not_duplicates(tmp_path):
    """Same place and result for two athletes (e.g. a tie in the high jump)."""
    a = siffa_line(last="DUPONT", first="Anna", licence="")
    b = siffa_line(last="MARTIN", first="Lea", licence="")
    h = results_from(tmp_path, [a, b])
    assert sorted(r.last_name for r in h.results) == ["DUPONT", "MARTIN"]
    assert h.duplicates_removed == 0
