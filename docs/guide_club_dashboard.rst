Club Dashboard Building Blocks
==============================

This guide describes the modules that turn the SI-FFA exports of a club into
the data of a records dashboard.  They are used by the
`acl_performances <https://github.com/AthleticClubLyonnais/acl_performances>`_
web application (the first user of the library), which keeps only the page template
and the data publishing.  Everything that is specific to a club is passed as a
parameter: see *Club-specific settings* below.

Pipeline
--------

.. code-block:: text

   SI-FFA exports (*.csv)      records workbook (*.xlsx)     manual file (*.csv)
          │                            │                            │
   read_siffa_exports          read_records_workbook        read_manual_entries
          │                            │                            │
   build_club_results ──────────► club events ◄─────────────────────┤
          │                                                         │
   list[ClubResult] ──► Exclusions (RGPD) ──► analyze_relays ◄──────┘
          │                                          │
   rules (wind, masters)               BeatenRelayRecord, report rows

Reading SI-FFA exports
----------------------

.. code-block:: python

   from athletics_performance import Diagnostics, read_siffa_exports, build_club_results

   diag = Diagnostics()
   rows = read_siffa_exports("data/perfs", diag)          # raw rows, validated
   records = read_records_workbook("data/club_records_latest.xlsx", diag)
   events = list(dict.fromkeys(r.event for r in records))
   history = build_club_results(rows, events, diag)
   # no records workbook? build_club_results(rows) uses STANDARD_EVENTS

   history.results            # list[ClubResult]
   history.unrecognized       # Counter: events not in the workbook (trails...)
   history.duplicates_removed # same result seen in two club exports

``read_siffa_exports`` rejects a file whose header does not have the 76
standard columns (plus the optional ``LICENCE`` column) or whose key columns
moved, repairs a stray ``;`` inside ``ESSAI`` and reports malformed lines.

Each :class:`~athletics_performance.siffa.ClubResult` is immutable and offers
``date_int``, ``date_fr``, ``athlete_key`` and ``to_performance()`` which
returns a regular :class:`~athletics_performance.Performance` (times and
distances only; combined-event point totals raise ``ValueError``).

Cross-country, road races and trails
------------------------------------

``build_club_results`` only keeps what can be attached to an event of the
records workbook.  Cross-country, trails and road races of a free distance are
handled by :func:`~athletics_performance.outdoor.build_outdoor_results`, from
the **same raw rows** (so the same duplicate removal applies):

.. code-block:: python

   from athletics_performance import build_outdoor_results, week_highlights

   outdoor = build_outdoor_results(rows, history.results)
   outdoor.results            # list of OutdoorResult, sorted by date
   outdoor.ignored            # off-stadium names that are none of the three
   week_highlights(outdoor.results, datetime.date(2026, 11, 30))

An :class:`~athletics_performance.outdoor.OutdoorResult` carries the place,
the time, the distance read from the names (and the pace), a ``course_name``
shared by all editions of a race (``"Foulée Vénissiane"`` whatever the
spelling, year or edition number) and ``flags``: ``PODIUM`` (top 3), ``TOP10``,
``TOP25`` (place in the race), ``BEST_TIME`` (a "PB": road races over a
standard distance only, 5 km, 10 km, half and full marathon),
``BEST_COURSE`` (fastest time of the athlete on this course and distance, road
and trail) and ``IN_RECORDS`` (the line is also attached to the records
workbook).  Cross-country is ranked by place only; road races and
trails keep their time.  Missing accents of course names are restored from
``WORD_ACCENTS`` and variants of one course are merged through
``COURSE_ALIASES``: both are plain dictionaries to extend.

Records and relays
------------------

``read_records_workbook`` returns :class:`~athletics_performance.club_records.ClubRecord`
objects.  Event names that differ only by case or spacing are unified (with a
warning).  ``analyze_relays`` compares the relay results of the history, and
those typed by hand, with the relay records:

.. code-block:: python

   analysis = analyze_relays(history.results, records, manual.relays, exclusions)
   analysis.events      # relays that beat a record (BeatenRelayRecord)
   analysis.patches     # latest relay per record: the new effective record
   analysis.confirmed   # workbook records found in the data, with exact date
   analysis.report      # rows to verify (same time, older than the record...)

``unverified_records_report`` builds the list of workbook records that the
SI-FFA history cannot confirm.

Manual results
--------------

``read_manual_entries`` reads the ``;``-separated file of results typed by
hand (individual or relay).  Each invalid line is reported with its line
number and skipped; a result that SI-FFA already holds is ignored.

GDPR opt-out
------------

:class:`~athletics_performance.privacy.Exclusions` reads a file with one
licence per line (``123456`` anonymises, ``123456;supprimer`` removes) and
replaces the names of excluded athletes found in free text such as relay
compositions.

Rules
-----

``athletics_performance.rules`` holds the competition rules used for records:
``is_wind_legal`` (outdoor sprints, hurdles and horizontal jumps above
``+2.0 m/s`` do not count), ``masters_bracket`` (M0 to M7 from the age reached
in the athletics season, based on :meth:`Athlete.category_code`) and
:meth:`Performance.season_of`.

Club-specific settings
----------------------

The library contains no club name or number.  What differs from one club to
another is given by the caller:

.. code-block:: python

   from athletics_performance import ClubSections, read_siffa_exports
   from athletics_performance.club_records import (
       records_workbook_date, records_workbook_name, unverified_records_report,
   )

   # Sections of a multi-section club: deduced from the SI-FFA club number or label
   # when the optional ``LICENCE`` column is absent.  Empty by default.
   sections = ClubSections(
       numbers={"075902": "NORD", "075903": "SUD"},
       label_words=(("NORD", "NORD"), ("SUD", "SUD")),
   )
   rows = read_siffa_exports("data/perfs", diag, sections=sections)

   # File names of the records workbook: ``<prefix>_latest.xlsx`` and
   # ``<prefix>_YYYYMMDD.xlsx`` (default prefix ``club_records``).
   records_workbook_name(prefix="ace_records")

   # Label the period in which a record could not be checked, from the year of the record.
   unverified_records_report(
       records, periods=[(0, "before 2003"), (2003, "2003 to 2019"), (2020, "2020 onwards")]
   )

Results from athle.fr (no SI-FFA access needed)
-----------------------------------------------

The public results base of athle.fr lists the results of a club, 250 lines per
page, most recent first.  ``fetch_base_athle`` reads it back to a date and
``to_siffa_rows`` lays the lines out like a SI-FFA export, so ``build_club_results``
and the rest of the pipeline apply unchanged:

.. code-block:: python

   import datetime
   from athletics_performance import fetch_base_athle, months_ago, build_club_results

   history = fetch_base_athle("075901", since=months_ago(3))   # last 3 months
   rows = history.to_siffa_rows(club_id="075901")
   results = build_club_results(rows).results

The page has no licence number, competition name, event code or relay members:
those columns stay empty.  Dates carry no year on the page: it is the *season*
of the query (a civil year on athle.fr), so a period over New Year reads two
seasons.  See ``notebooks/performance_baseathle.ipynb``.
