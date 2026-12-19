"""Tests for formatting helpers and competition rules."""

import datetime

import pytest

from athletics_performance import Performance
from athletics_performance.formatting import (
    date_fr_to_int,
    format_result,
    int_to_date_fr,
    normalize_label,
)
from athletics_performance.rules import (
    is_wind_legal,
    masters_bracket,
    siffa_masters_bracket,
)


class TestFormatting:
    @pytest.mark.parametrize(
        "value, unit, expected",
        [
            (11.5, "s", "11''50"),
            (9.0, "s", "9''00"),
            (62.34, "s", "1'02''34"),
            (4475.0, "s", "1h14'35''"),
            (4475.5, "s", "1h14'35''50"),
            (7.45, "m", "7m45"),
            (59.999, "s", "1'00''00"),
        ],
    )
    def test_format_result(self, value, unit, expected):
        assert format_result(value, unit) == expected

    def test_normalize_label(self):
        assert normalize_label(" 50m  Haies (65) ") == normalize_label("50m haies (65)")
        assert normalize_label("L’Ekiden") == "l'ekiden"

    def test_date_round_trip(self):
        assert date_fr_to_int("06/12/2026") == 20261206
        assert int_to_date_fr(20261206) == "06/12/2026"


class TestSeason:
    def test_season_of(self):
        assert Performance.season_of(datetime.date(2026, 8, 31)) == 2026
        assert Performance.season_of(datetime.date(2026, 9, 1)) == 2027

    def test_yos_uses_season_of(self):
        p = Performance("p", datetime.date(2026, 12, 6), 1.0, "time", "s")
        assert p.yos == 2027


class TestMasters:
    def test_bracket_boundaries(self):
        on = datetime.date(2027, 3, 1)  # season 2027
        assert masters_bracket(1992, on) == 0  # 35
        assert masters_bracket(1993, on) is None  # 34
        assert masters_bracket(1953, on) == 7  # 74
        assert masters_bracket(1952, on) is None  # 75

    def test_bracket_uses_season_not_calendar_year(self):
        # born 1992: 34 in calendar 2026, but 35 in season 2027 (from September)
        assert masters_bracket(1992, datetime.date(2026, 8, 31)) is None
        assert masters_bracket(1992, datetime.date(2026, 9, 1)) == 0

    def test_invalid_birth_year(self):
        assert masters_bracket("", datetime.date(2026, 1, 1)) is None

    def test_siffa_category_filter(self):
        on = datetime.date(2026, 12, 6)
        # born 1980: 47 in season 2027 -> M2
        assert siffa_masters_bracket("V2", 1980, on) == 2
        assert siffa_masters_bracket("M3", 1980, on) == 2
        assert siffa_masters_bracket("F40", 1980, on) == 2
        assert siffa_masters_bracket("SE", 1980, on) is None


class TestWind:
    @pytest.mark.parametrize(
        "event, indoor, wind, expected",
        [
            ("100m", False, "+2,1", False),
            ("100m", False, "+2,0", True),
            ("100m", False, "", True),
            ("100m", True, "+5,0", True),
            ("Longueur", False, "+3,0", False),
            ("Triple saut", False, "+2,5", False),
            ("110m Haies (106)", False, "+2,4", False),
            ("800m", False, "+9,0", True),
            ("100m", False, "n/a", True),
        ],
    )
    def test_is_wind_legal(self, event, indoor, wind, expected):
        assert is_wind_legal(event, indoor, wind) is expected


class TestNormalizeSex:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("Homme", "M"),
            ("h", "M"),
            ("M", "M"),
            (" men ", "M"),
            ("Femme", "F"),
            ("féminin", "F"),
            ("W", "F"),
            ("Mixte", "X"),
            ("x", "X"),
            ("", None),
            ("?", None),
            (None, None),
        ],
    )
    def test_spellings(self, raw, expected):
        from athletics_performance import normalize_sex

        assert normalize_sex(raw) == expected

    def test_labels_cover_the_three_codes(self):
        from athletics_performance import SEX_LABELS

        assert SEX_LABELS == {"M": "Homme", "F": "Femme", "X": "Mixte"}
