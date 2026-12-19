"""Build the data of a club-records dashboard from SI-FFA exports.

The example is self-contained: it first writes synthetic exports and a records
workbook (see ``_synthetic.py``), then runs the whole pipeline::

    SI-FFA exports -> ClubResult list -> GDPR exclusions -> records beaten

Run with::

    uv run python examples/02_club_dashboard.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from _synthetic import make_demo_data  # noqa: E402

from athletics_performance import (  # noqa: E402
    Diagnostics,
    Exclusions,
    build_club_results,
    read_manual_entries,
    read_records_workbook,
    read_siffa_exports,
)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        files = make_demo_data(tmp)
        diag = Diagnostics()

        # 1. Read and validate the raw exports, and the club records workbook.
        rows = read_siffa_exports(str(files["perfs"]), diag)
        records = read_records_workbook(str(files["records"]), diag)

        # 2. Attach every SI-FFA line to an event.  Here we use the events of the
        #    records workbook; without a workbook, omit the argument and the
        #    standard federation vocabulary (STANDARD_EVENTS) is used.
        events = list(dict.fromkeys(r.event for r in records))
        history = build_club_results(rows, events, diag)
        print(
            f"{len(history.results)} results, "
            f"{history.duplicates_removed} duplicate(s) removed, "
            f"{sum(history.unrecognized.values())} unrecognised line(s)"
        )

        # 3. GDPR: honour the opt-out file (3051288 is anonymised, 3051299 removed).
        exclusions = Exclusions(str(files["exclusions"]), history.results)
        print(exclusions.summary())

        # 4. Results typed by hand (none here) and records beaten.
        units = {r.event: r.unit for r in records}
        manual = read_manual_entries(None, events, units, history.results, diag)
        assert not manual.results

        best = {r.event: r for r in records if r.sex == "M" and r.is_individual}
        print("\nMen's records beaten:")
        for result in sorted(history.results, key=lambda r: r.date):
            record = best.get(result.event)
            if not record or result.sex != "M":
                continue
            mode = exclusions.mode(result.athlete_key)
            if mode == "supprime":
                continue
            if result.value < record.value_effective:
                who = (
                    exclusions.label(result.athlete_key)
                    if mode == "anonyme"
                    else f"{result.first_name} {result.last_name}"
                )
                print(
                    f"  {result.event}: {result.perf_text} by {who} "
                    f"on {result.date_fr} (record was {record.performance})"
                )


if __name__ == "__main__":
    main()
