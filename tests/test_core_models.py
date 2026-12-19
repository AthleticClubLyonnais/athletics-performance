"""Tests for the core domain models: Athlete, Club, ClubMembership, Event, Performance."""

from datetime import date

import pytest

from athletics_performance import (
    EVENT_CATALOG,
    Athlete,
    Club,
    ClubMembership,
    Diagnostics,
    Event,
    Performance,
)


class TestAthlete:
    def test_licence_is_coerced_to_str(self):
        a = Athlete(
            licence=123456, last_name="Dupont", first_name="Jeanne", yob=2006, sex="F"
        )
        assert a.licence == "123456"

    def test_invalid_sex_rejected(self):
        with pytest.raises(ValueError, match="sex must be"):
            Athlete(licence="1", last_name="X", first_name=None, yob=2000, sex="X")  # type: ignore[arg-type]

    def test_is_hashable_and_comparable(self):
        a = Athlete("1", "Dupont", "Jeanne", 2006, "F")
        b = Athlete("1", "Dupont", "Jeanne", 2006, "F")
        assert a == b
        assert len({a, b}) == 1

    def test_full_name(self):
        assert Athlete("1", "Dupont", "Jeanne", 2006, "F").full_name
        assert "Dupont" in Athlete("1", "Dupont", None, 2006, "F").full_name

    @pytest.mark.parametrize(
        ("yob", "yos", "expected"),
        [
            (2022, 2026, "BB"),
            (2018, 2026, "EA"),
            (2015, 2026, "PO"),
            (2013, 2026, "BE"),
            (2011, 2026, "MI"),
            (2009, 2026, "CA"),
            (2007, 2026, "JU"),
            (2004, 2026, "ES"),
            (1995, 2026, "SE"),
            (1982, 2026, "M1"),
            (1960, 2026, "M6"),
        ],
    )
    def test_category_code_boundaries(self, yob, yos, expected):
        assert Athlete.category_code(yob, yos) == expected

    def test_category_uses_sex_suffix(self):
        a = Athlete("1", "Dupont", "Jeanne", 2012, "F")
        assert a.category(2026).endswith("F")


class TestClub:
    def test_derives_department_and_ligue(self):
        c = Club(club_id="075901", name="AC Exemple")
        assert c.dept_code == "075"
        assert c.ligue_code == "I-F"

    def test_unknown_department_has_empty_ligue(self):
        c = Club(club_id="999001", name="Unknown")
        assert c.ligue_code == ""

    def test_club_id_must_have_six_characters(self):
        with pytest.raises(ValueError, match="6 characters"):
            Club(club_id="123", name="Bad")


class TestClubMembership:
    def test_active_period(self):
        m = ClubMembership("1", "075901", date(2022, 1, 1), date(2024, 12, 31))
        assert m.is_active(date(2023, 6, 1))
        assert not m.is_active(date(2021, 12, 31))
        assert not m.is_active(date(2025, 1, 1))

    def test_open_ended_membership_is_active_today(self):
        assert ClubMembership("1", "075901", date(2000, 1, 1)).is_active()


class TestEvent:
    def test_catalog_is_populated(self):
        assert "100m" in EVENT_CATALOG
        assert EVENT_CATALOG["100m"].unit == "s"

    def test_invalid_measurement_rejected(self):
        with pytest.raises(ValueError, match="measurement"):
            Event("x", "x", "weight", "s")  # type: ignore[arg-type]

    def test_invalid_unit_rejected(self):
        with pytest.raises(ValueError, match="unit"):
            Event("x", "x", "time", "kg")  # type: ignore[arg-type]


class TestPerformance:
    def _perf(self, **kw):
        base = {
            "perf_id": "P1",
            "date": date(2026, 3, 15),
            "result_value": 12.34,
            "measurement": "time",
            "unit": "s",
            "athlete_id": "1",
            "event_id": "100m",
        }
        base.update(kw)
        return Performance(**base)

    def test_derives_ids_from_objects(self):
        a = Athlete("42", "Dupont", "Jeanne", 2006, "F")
        p = Performance(
            "P1",
            date(2026, 3, 15),
            12.34,
            "time",
            "s",
            athlete=a,
            event=EVENT_CATALOG["100m"],
        )
        assert p.athlete_id == "42"
        assert p.event_id == "100m"

    def test_type_checks_on_objects(self):
        with pytest.raises(TypeError):
            self._perf(athlete="not-an-athlete")
        with pytest.raises(TypeError):
            self._perf(event="not-an-event")

    @pytest.mark.parametrize(
        ("raw", "measurement", "expected"),
        [
            ("12,34", "time", 12.34),
            ("1:23.45", "time", 83.45),
            ("1:02:03.5", "time", 3723.5),
            ("6,78", "distance", 6.78),
        ],
    )
    def test_result_strings_are_parsed(self, raw, measurement, expected):
        unit = "s" if measurement == "time" else "m"
        p = self._perf(result_value=raw, measurement=measurement, unit=unit)
        assert p.result_value == pytest.approx(expected)

    @pytest.mark.parametrize("value", ["15/03/2026", "2026-03-15"])
    def test_date_strings_are_parsed(self, value):
        assert self._perf(date=value).date == date(2026, 3, 15)

    def test_invalid_date_rejected(self):
        with pytest.raises(ValueError, match="format"):
            self._perf(date="March 15th")

    @pytest.mark.parametrize(
        ("on", "season"),
        [
            (date(2025, 8, 31), 2025),
            (date(2025, 9, 1), 2026),
            (date(2026, 1, 1), 2026),
        ],
    )
    def test_season_boundaries(self, on, season):
        assert Performance.season_of(on) == season
        assert self._perf(date=on).yos == season

    def test_convert_is_idempotent(self):
        p = self._perf()
        assert p.convert() == 12.34
        p.result_value = "12.50"  # type: ignore[assignment]
        assert p.convert() == 12.5

    def test_repr_mentions_identifiers(self):
        assert "P1" in repr(self._perf())


class TestDiagnostics:
    def test_records_and_status(self, capsys):
        d = Diagnostics()
        d.info("hello")
        d.warn("careful")
        assert d.ok
        d.error("boom")
        assert not d.ok
        out = capsys.readouterr().out
        assert "hello" in out and "careful" in out and "boom" in out
        assert "warnings=1" in repr(d) and "errors=1" in repr(d)

    def test_silent_mode(self, capsys):
        d = Diagnostics(echo=False)
        d.warn("a")
        d.error("b")
        d.info("c")
        assert capsys.readouterr().out == ""
        assert d.warnings == ["a"] and d.errors == ["b"]
