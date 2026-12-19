"""Score a performance, convert categories and resolve event names.

Run with::

    uv run python examples/01_scores_and_performances.py
"""

from datetime import date

from athletics_performance import (
    EventRegistry,
    Athlete,
    Performance,
    ScoringTableResolver,
    ScoringTables,
    format_result,
)


def main() -> None:
    athlete = Athlete(
        licence="5038216", last_name="Brunet", first_name="Julien", yob=1992, sex="M"
    )
    perf = Performance(
        perf_id="demo-1",
        date=date(2015, 7, 4),
        result_value="9,86",  # strings are parsed: "11,52", "1:23.45", "1:02:03.5"
        measurement="time",
        unit="s",
        athlete=athlete,
        event_id="100m",
    )

    season = perf.yos
    print(
        f"{athlete.full_name}: {format_result(perf.result_value, 's')} on {perf.date}"
    )
    print(f"  season {season}, category {athlete.category(season)}")

    # World Athletics 2025 points (lazy-loaded on first use)
    tables = ScoringTables.load()
    print(f"  World Athletics points: {perf.score_points(tables, 'M')}")
    print(
        f"  time needed for 1000 points: {tables.performance_for_points('M', '100m', 1000):.2f} s"
    )

    # Scoring table picked from the athlete's category (adds the youth tables)
    table = ScoringTableResolver.get(athlete.category(season))
    print(f"  table for {athlete.category(season)}: {type(table).__name__}")

    # Multilingual event names
    registry = EventRegistry()
    for label in ("100m", "100 mètres", "Saut en longueur", "long_jump"):
        print(f"  {label!r:22} -> {registry.resolve(label)}")


if __name__ == "__main__":
    main()
