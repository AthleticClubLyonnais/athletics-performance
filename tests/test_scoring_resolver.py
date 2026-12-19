"""Tests for scoring-table helpers, youth tables and the lazy resolver."""

import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from athletics_performance import (
    BEYouthScoringTable,
    MIYouthScoringTable,
    ScoringTableResolver,
    WorldAthletics2025ScoringTable,
)


@pytest.fixture
def youth_df():
    return pd.DataFrame(
        {
            "sex": ["M"] * 4 + ["W"] * 2,
            "event": ["50m", "50m", "50m", "LJ", "50m", "LJ"],
            "points": [10, 20, 30, 15, 12, 18],
            "performance": [9.0, 8.0, 7.0, 3.0, 9.5, 2.5],
        }
    )


@pytest.mark.parametrize("table_cls", [BEYouthScoringTable, MIYouthScoringTable])
class TestYouthTables:
    def test_time_event_takes_best_reached_level(self, table_cls, youth_df):
        t = table_cls(youth_df)
        assert t.score("M", "50m", 8.0) == 20
        assert t.score("M", "50m", 7.5) == 20
        assert t.score("M", "50m", 6.9) == 30
        assert t.score("M", "50m", 9.5) == 0

    def test_distance_event_takes_best_reached_level(self, table_cls, youth_df):
        t = table_cls(youth_df)
        assert t.score("M", "LJ", 3.5) == 15
        assert t.score("M", "LJ", 2.0) == 0

    def test_unknown_event_scores_zero(self, table_cls, youth_df):
        assert table_cls(youth_df).score("M", "Javelot", 30.0) == 0

    def test_inverse_lookup(self, table_cls, youth_df):
        t = table_cls(youth_df)
        assert t.performance_for_points("M", "50m", 20) == pytest.approx(8.0)
        with pytest.raises(ValueError, match="No performance data"):
            t.performance_for_points("M", "50m", 99)

    def test_available_events(self, table_cls, youth_df):
        t = table_cls(youth_df)
        assert t.available_events() == ["50m", "LJ"]
        assert t.available_events("W") == ["50m", "LJ"]
        assert t.available_events("M") == ["50m", "LJ"]


class TestParsingHelpers:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("9.58", 9.58),
            ("8,95", 8.95),
            ("1:30.25", 90.25),
            ("1:02:45.50", 3765.5),
        ],
    )
    def test_parse_performance(self, raw, expected):
        parse = WorldAthletics2025ScoringTable._parse_performance
        assert parse(raw) == pytest.approx(expected)

    def test_is_time_event(self):
        assert BEYouthScoringTable._is_time_event("100m")
        assert not BEYouthScoringTable._is_time_event("LJ")


class TestSexConvention:
    """Callers use M/F (like the rest of the package); tables store M/W."""

    @pytest.mark.parametrize("table_cls", [WorldAthletics2025ScoringTable])
    def test_f_w_and_french_spellings_are_equivalent(self, table_cls):
        t = table_cls.load()
        expected = t.score("W", "100m", 11.5)
        assert expected > 0
        assert t.score("F", "100m", 11.5) == expected
        assert t.score("Femme", "100m", 11.5) == expected
        assert t.available_events("F") == t.available_events("W")

    def test_unknown_or_mixed_sex_scores_zero(self):
        t = WorldAthletics2025ScoringTable.load()
        assert t.score("X", "100m", 11.5) == 0
        assert t.score("", "100m", 11.5) == 0


class TestPackagedYouthTables:
    """The shipped parquet (built from the FFA PDFs 2025-2028)."""

    @pytest.fixture(params=["BE", "MI"])
    def table(self, request):
        cls = {"BE": BEYouthScoringTable, "MI": MIYouthScoringTable}[request.param]
        return cls.load()

    def test_both_sexes_and_si_units(self, table):
        assert {"50m", "HJ", "LJ", "SP", "JT", "1000m"} <= set(
            table.available_events("M")
        )
        assert set(table.available_events("F")) == set(table.available_events("W"))
        # 50 points is the top of the scale; units are seconds and metres
        assert 5.0 < table.performance_for_points("M", "50m", 50) < 7.0
        assert 5.0 < table.performance_for_points("M", "LJ", 50) < 8.0

    def test_points_never_decrease_when_performance_improves(self, table):
        for sex in ("M", "F"):
            for event in table.available_events(sex):
                times = table._is_time_event(event)
                grid = [
                    table.performance_for_points(sex, event, p)
                    for p in range(1, 51)
                    if not table._event_rows(sex, event).query("points == @p").empty
                ]
                best = grid[-1]
                worst = grid[0]
                assert (best < worst) if times else (best > worst)
                better = best * 0.99 if times else best * 1.01
                assert table.score(sex, event, better) == 50

    def test_scores_known_levels(self):
        be = BEYouthScoringTable.load()
        assert be.score("M", "50m", 6.32) == 50
        assert be.score("M", "50m", 11.66) == 1
        assert be.score("M", "50m", 11.67) == 0
        # 1000m is stored in seconds: 5:35.57 earns the first point
        assert be.score("M", "1000m", 335.57) == 1
        assert be.score("M", "LJ", 6.53) == 50
        assert be.score("F", "LJ", 5.67) == 50

    @pytest.mark.filterwarnings("ignore:.*not monotonic:UserWarning")
    def test_matches_the_pdf_when_rebuilt(self):
        pytest.importorskip("pdfplumber")
        built = BEYouthScoringTable.build_from_pdfs()
        loaded = BEYouthScoringTable.load()
        key = ["sex", "event", "points"]
        a = built._df.sort_values(key).reset_index(drop=True)
        b = loaded._df.sort_values(key).reset_index(drop=True)
        pd.testing.assert_frame_equal(a, b, check_dtype=False)


class TestYouthPdfParser:
    @pytest.mark.parametrize(
        ("header", "event"),
        [
            ("50m\nElectrique", "50m"),
            ("1 000m\nElectrique", "1000m"),
            ("50m haies\n(84) -\nSalle et\nEstival\nElectrique", "50mH"),
            ("Triple-Saut", "TJ"),
            ("Poids (3\nKg)", "SP"),
            ("3 000m\nMarche\nElectrique", "3000mW"),
            ("4 x 60m\nElectrique", "4x60m"),
            ("4 x 60m\nElectrique\nMixte", "4x60mix"),
        ],
    )
    def test_event_headers(self, header, event):
        from athletics_performance._youth_pdf import event_id_from_header

        assert event_id_from_header(header) == event

    def test_unknown_header_is_an_error(self):
        from athletics_performance._youth_pdf import event_id_from_header

        with pytest.raises(ValueError, match="unknown event"):
            event_id_from_header("Cyclisme")

    @pytest.mark.parametrize(
        ("event", "raw", "expected"),
        [
            ("50m", 1166, 11.66),
            ("1000m", 22783, 147.83),
            ("2000mW", 170760, 1027.6),
            ("HJ", 185, 1.85),
        ],
    )
    def test_value_to_si(self, event, raw, expected):
        from athletics_performance._youth_pdf import value_to_si

        assert value_to_si(event, raw) == pytest.approx(expected)

    def test_source_quirks_are_reported_not_hidden(self):
        pytest.importorskip("pdfplumber")
        from athletics_performance._youth_pdf import build_youth_table

        with pytest.warns(UserWarning, match="not monotonic"):
            build_youth_table(BEYouthScoringTable.PDF_DIR)


class TestWorldAthleticsTable:
    @pytest.fixture
    def table(self):
        return WorldAthletics2025ScoringTable.load()

    def test_score_round_trip(self, table):
        events = table.available_events("M")
        assert "100m" in events
        points = table.score("M", "100m", 10.50)
        assert points > 0
        # a faster time never scores fewer points
        assert table.score("M", "100m", 10.30) >= points

    def test_events_are_filtered_by_sex(self, table):
        assert set(table.available_events("W")) <= set(table.available_events())


class TestResolver:
    def test_import_does_not_parse_pdfs(self):
        """Importing the package must stay cheap: tables load on first use."""
        code = (
            "import athletics_performance as ap;"
            "print(ap.ScoringTableResolver._defaults_loaded)"
        )
        out = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=True,
            cwd=Path(__file__).resolve().parent.parent,
        ).stdout.strip()
        assert out == "False"

    def test_sex_suffix_is_stripped(self):
        assert ScoringTableResolver.get("SEM") is ScoringTableResolver.get("SEF")
        assert isinstance(
            ScoringTableResolver.get("SEM"), WorldAthletics2025ScoringTable
        )

    def test_youth_categories_resolve(self):
        assert isinstance(ScoringTableResolver.get("BEF"), BEYouthScoringTable)
        assert isinstance(ScoringTableResolver.get("MIM"), MIYouthScoringTable)

    def test_unknown_category(self):
        assert ScoringTableResolver.get("ZZ") is None
        assert ScoringTableResolver.get("") is None

    def test_failed_table_warns_instead_of_hiding(self, monkeypatch):
        from athletics_performance import scoring_tables as st

        def boom():
            raise OSError("missing")

        monkeypatch.setattr(st.BEYouthScoringTable, "load", staticmethod(boom))
        monkeypatch.setattr(st.ScoringTableResolver, "_tables", {})
        with pytest.warns(RuntimeWarning, match="BE youth"):
            st._init_scoring_tables()
