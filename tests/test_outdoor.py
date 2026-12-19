"""Tests of :mod:`athletics_performance.outdoor`."""

import datetime

import pytest

from athletics_performance.outdoor import (
    BEST_PLACE,
    BEST_COURSE,
    BEST_TIME,
    PODIUM,
    TOP10,
    build_outdoor_results,
    course_key,
    discipline_of,
    distance_km,
    week_highlights,
)
from athletics_performance.siffa import SIFFA_NCOL


def raw(date, fam, comp, ev, perf="", place="", lic="1", cat="SE", sex="F"):
    """Raw SI-FFA row (as returned by ``read_siffa_exports``)."""
    r = [""] * (SIFFA_NCOL + 2)
    r[1], r[2], r[4], r[7], r[13] = date, comp, "LYON", fam, ev
    r[18], r[19], r[31], r[32] = place, perf, "DUPONT", "Anna"
    r[34], r[35], r[36], r[37] = cat, sex, "1990", lic
    r[0] = comp[:5]
    return r


@pytest.mark.parametrize(
    ("fam", "comp", "ev", "expected"),
    [
        ("CR", "Cross de Lyon", "Cross court", "cross"),
        ("CR", "Trail des Monts", "Trail 20 km", "trail"),
        ("HS", "Corrida", "10 km", "route"),
        ("HS", "Marche nordique", "Marche nordique 10 km", None),
        ("PI", "Meeting", "100m", None),
    ],
)
def test_discipline(fam, comp, ev, expected):
    assert discipline_of(fam, comp, ev) == expected


def test_distance_and_course_key():
    assert distance_km("Marathon", "") == pytest.approx(42.195)
    assert course_key("Cross X 2024") == course_key("Cross X 2025")


def test_highlights_flags_and_week():
    rows = [
        raw("01/11/2026", "CR", "Cross Bachasse", "Cross", "", "12"),
        raw("01/12/2026", "CR", "Cross Bachasse", "Cross", "", "2"),
        raw("02/12/2026", "HS", "10 km de Lyon", "10 km", "40'00''", "30", lic="2"),
        raw("02/12/2025", "HS", "10 km de Lyon", "10 km", "41'00''", "40", lic="2"),
    ]
    h = build_outdoor_results(rows)
    assert len(h.results) == 4
    cross = [r for r in h.results if r.discipline == "cross"]
    assert cross[1].flags & PODIUM and cross[1].flags & BEST_PLACE
    assert not cross[0].flags & (PODIUM | TOP10)
    route = [r for r in h.results if r.discipline == "route"]
    assert route[1].flags & BEST_TIME
    wk = week_highlights(h.results, datetime.date(2026, 11, 30))
    assert [r.place for r in wk] == [2, 30]


def test_duplicates_and_no_result():
    a = raw("01/12/2026", "CR", "Cross", "Cross", "", "5")
    h = build_outdoor_results(
        [a, list(a), raw("01/12/2026", "CR", "Cross", "Cross", "", "", lic="3")]
    )
    assert (len(h.results), h.duplicates_removed, h.no_result) == (1, 1, 1)


def test_course_label_and_key_merge_spellings():
    from athletics_performance.outdoor import course_label

    assert (
        course_label(["FOULEE VENISSIANE", "Foulee Venissiane"]) == "Foulée Vénissiane"
    )
    assert course_label(["Trail De L'Abbaye"]) == "Trail de l'Abbaye"
    assert course_key("La SaintéLyon 2024") == course_key("SAINTELYON")
    assert course_key("Cross des Papilottes") == course_key("Cross des Papillotes")
    assert course_key("Run In Lyon by Harmonie Mutuelle") == course_key("Run In Lyon")


def test_pb_is_per_distance_on_road_and_per_course_on_trail():
    rows = [
        raw("01/01/2025", "HS", "Corrida A", "10 km", "40'00''", "50", lic="9"),
        raw(
            "01/01/2026", "HS", "Autre course", "10 Km Route", "39'00''", "40", lic="9"
        ),
        raw("01/01/2025", "HS", "Trail Z", "Trail 20 km", "2h00'00''", "9", lic="9"),
        raw(
            "01/01/2026", "HS", "Autre trail", "Trail 20 km", "1h50'00''", "9", lic="9"
        ),
    ]
    h = build_outdoor_results(rows)
    road = [r for r in h.results if r.discipline == "route"]
    trail = [r for r in h.results if r.discipline == "trail"]
    assert road[1].flags & BEST_TIME  # faster than any previous 10 km
    assert not trail[1].flags & (
        BEST_TIME | BEST_COURSE
    )  # another course: not comparable
    assert not road[1].flags & BEST_COURSE  # different course
    assert trail[0].flags & TOP10 and trail[1].flags & TOP10


def test_impossible_pace_is_dropped_and_ignored_names_counted():
    rows = [
        raw("01/01/2026", "HS", "Corrida", "10 km", "5'00''", "7"),
        raw(
            "01/01/2026",
            "HS",
            "Marche",
            "Marche nordique 5 km",
            "40'00''",
            "3",
            lic="4",
        ),
        raw(
            "01/01/2026",
            "HS",
            "Parcours chrono",
            "Parcours chrono",
            "15'00''",
            "3",
            lic="5",
        ),
    ]
    h = build_outdoor_results(rows)
    assert h.results[0].value is None and h.results[0].place == 7
    assert h.ignored["Parcours chrono"] == 1


def test_best_place_limited_to_first_places():
    rows = [
        raw("01/11/2025", "CR", "Cross Q", "Cross", "", "90"),
        raw("01/11/2026", "CR", "Cross Q", "Cross", "", "80"),
    ]
    assert not build_outdoor_results(rows).results[1].flags & BEST_PLACE


def test_pb_only_on_standard_road_distance_and_course_record_elsewhere():
    rows = [
        raw("01/01/2025", "HS", "Corrida A", "7 km", "30'00''", "50", lic="9"),
        raw("01/01/2026", "HS", "Corrida A", "7 km", "29'00''", "40", lic="9"),
        raw("01/01/2025", "HS", "Trail Z", "Trail 20 km", "2h00'00''", "9", lic="9"),
        raw("01/01/2026", "HS", "Trail Z", "Trail 20 km", "1h50'00''", "9", lic="9"),
    ]
    h = build_outdoor_results(rows)
    road = [r for r in h.results if r.discipline == "route"]
    trail = [r for r in h.results if r.discipline == "trail"]
    assert not road[1].flags & BEST_TIME  # 7 km is not a standard distance
    assert road[1].flags & BEST_COURSE and trail[1].flags & BEST_COURSE
    assert not trail[1].flags & BEST_TIME
