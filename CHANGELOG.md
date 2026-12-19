# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-19

### Added
- **athle.fr results base** (`baseathle` module): `BaseAthleQuery` (club, season, filters), `parse_base_athle_page`, `parse_base_athle_line`, `fetch_base_athle(club, since, until)` (newest first, stops once `since` is passed, two seasons over New Year), `months_ago`, `to_siffa_rows` and `write_siffa_csv` (SI-FFA style table, read back by `read_siffa_exports`); notebook `performance_baseathle.ipynb`; `network` pytest marker for the live check (skipped by default)

### Fixed
- `build_club_results`: two different athletes with the same place and result in the same event and heat (e.g. a tie in the high jump) are no longer removed as duplicates

### Changed
- README: PyPI badge now served by shields.io, athle.fr results base documented (feature list, quick start, `-m network` test command)
- `python-dotenv` added to the `dev` dependency group (used by the `performance_baseathle.ipynb` notebook)

## [0.2.0] - 2026-12-19

### Changed
- **The package is now club-agnostic** (breaking): nothing specific to Athletic Club Lyonnais remains in the library
  - `siffa`: the hard-coded `CLUB_NUMBERS` and `CLUB_LABEL_WORDS` are replaced by the `ClubSections` dataclass (`numbers`, `label_words`, `ClubSections.section_of`); `section_of_club` and `read_siffa_exports` take an optional `sections` argument. By default nothing is deduced: the origin of a line is only what the `LICENCE` column says
  - `club_records`: the default records workbook prefix is `club_records` instead of `acl_records_club`; `records_workbook_name` and `records_workbook_date` accept a `prefix` argument, and the legacy `records_club_ACL_*` names are no longer recognised
  - `club_records`: the labels of the record periods (formerly hard-coded) are given by the new `periods` argument, a sequence of `(first year, label)` pairs; without it the *period* column is left empty
- Documentation, examples, notebooks and tests use synthetic data and neutral club names

## [0.1.0] - 2026-12-19

### Added
- `club_records`: `records_workbook_name` and `records_workbook_date`; the records workbook is now named `acl_records_club_YYYYMMDD.xlsx` (dated copy) and `acl_records_club_latest.xlsx` (stable copy overwritten at each run); the former `records_club_ACL_YYYYMMDD[_vN].xlsx` names are still understood
- `read_siffa_exports`: when the `LICENCE` column is absent or empty, the club of origin (ACL, ACD, ACM, ACT) is deduced from the club label and number of the line (`section_of_club`, `CLUB_NUMBERS`)
- **Cross-country, road races and trails** (`outdoor` module): `build_outdoor_results` turns the lines that `build_club_results` ignores into `OutdoorResult` objects (place, time, distance, pace, course shared by all editions, highlights top 3 / top 10 / top 25, PB on standard road distances, course record), `course_label` (display name of a course: case, accents), `course_key`, `distance_km`, `discipline_of`, `mark_highlights` and `week_highlights`
- **Club dashboard building blocks** (used by the `acl_performances` web application):
  - `siffa`: `read_siffa_exports` (validated reading of SI-FFA club exports), `parse_siffa_value`, `build_club_results` (attachment to club events, duplicates removal) and the immutable `ClubResult` with `to_performance()`
  - `club_records`: `read_records_workbook` / `ClubRecord`, relay record detection (`analyze_relays`, `BeatenRelayRecord`, `RelayAnalysis`) and `unverified_records_report`
  - `manual_entries`: `read_manual_entries` for results typed by hand (individual and relay)
  - `privacy`: `Exclusions` for the GDPR opt-out (anonymise or remove athletes by licence)
  - `rules`: `is_wind_legal`, `masters_bracket`, `siffa_masters_bracket`, `AGE_CATEGORIES`, `MASTERS_CATEGORIES`
  - `formatting`: `format_result`, `normalize_label`, date helpers; `diagnostics`: `Diagnostics`
  - `Performance.season_of(date)` static helper (`yos` now relies on it)
  - New dependency: `openpyxl`
  - `STANDARD_EVENTS`: default event vocabulary, so `build_club_results(rows)` works without a records workbook
  - SI-FFA columns are located **by name** (`SIFFA_COLUMNS`); only `DATE_COMPET`, `NOM_EPREUVE`, `PERF_FORMATEE`, `NOM` and `PRENOM` are required, the others degrade gracefully with a warning
  - French youth (BE, MI) scoring tables are now shipped as a normalised parquet file (seconds / metres, World Athletics event ids such as `50mH`, `HJ`, `2000mW`) and usable for scoring; the PDF parser became a maintenance tool (`scripts/build_youth_tables.py`)
  - Scoring tables accept `"M"` / `"F"` (and `"W"`, French spellings) for the sex; `score("F", ...)` used to return 0 on every table
  - Sex is harmonised everywhere as `"M"` / `"F"` / `"X"` (mixed): `normalize_sex`, `SEX_LABELS` (French spellings such as `Homme`, `femme`, `Mixte` are accepted on input)
  - Guide `guide_club_dashboard.rst`
- **Packaging for PyPI**: complete project metadata (keywords, classifiers, URLs, license file), `py.typed` marker, optional `s3` extra (`boto3`, `s3fs`), `flit_core>=3.12`, mypy configuration (the package passes `mypy` cleanly)
- `examples/` (scoring, club dashboard on synthetic data) and `notebooks/club_dashboard.ipynb`; both are executed by the test suite
- API reference page (`docs/modules.rst`) generated with autodoc; the documentation builds without warning
- Tests for the core models, storage backends (including a fake S3 client), medallion, event mapping reports and scoring-table helpers: 401 tests, 88 % coverage (CI fails under 85 %); doctests now run with the test suite
- CI: mypy, `twine check` and a coverage threshold in the test workflow; the publish workflow runs the tests, sets the version from the git tag and checks the metadata
- **Event Registry Expansion**: Extended event registry from 24 to 36 events covering all BE and MI French youth athletics categories (not in World Athletics referential)
- **Event Mapping Validation System**: New module for detecting unrecognized events and validating bronze→silver event mappings with detailed reporting
- **Silver Layer Transformations**: Declarative YAML-based data corrections with full reproducibility and audit trail
  - `Correction`, `TransformationRule`, `CorrectionRecord` dataclasses for type-safe rule definitions
  - `load_transformation_rules()` to parse YAML transformation specs
  - `identify_performances()` with two selector types: perf_ids (explicit list) and condition (complex matching)
  - `apply_transformations()` to apply rules with automatic audit manifest generation
  - `verify_reproducibility()` to ensure same input + rules = identical output
  - `save/load_corrections_manifest()` for audit trail storage
  - `report_transformations()` for human-readable summaries
- **Transformation Manifests**: Full audit trail tracking all corrections (rule_id, perf_id, field, old_value, new_value, applied_date, reviewer, source_file)
- **Performance Visualization Module**: Interactive Plotly-based charts with HTML export
  - `PerformanceVisualizer` class with 8 visualization methods
  - Athlete progression, performance distribution, multi-athlete time series
  - Event performance matrix (athlete × event heatmap)
  - Ranking charts, category analysis, statistics dashboard, season comparison
  - `export_to_html()` and `export_individual_html()` for HTML dashboard export
  - Interactive hover tooltips, zoom/pan, legend filtering on all charts
  - Responsive design for desktop/tablet/mobile
- Guide documentation for transformations workflow (guide_transformations.rst)
- GitHub Actions workflow for automated PyPI publishing on tagged releases
- GitHub Actions workflow for automated documentation deployment to GitHub Pages
- GitHub Actions workflow for testing and linting on all PRs and pushes
- PyPI and build status badges in README
- Release process documentation in README

### Fixed
- Importing the package took about 4 s because the youth scoring PDFs were parsed at import time; `ScoringTableResolver` now loads its tables on first use and warns (instead of silently ignoring) when a table cannot be loaded
- `S3DataStore.exists` raised on a missing object: S3 HEAD requests report a plain 404 client error, which is now handled
- Docstring examples that did not run (wrong `Athlete` signature, wrong category for a 2006 birth year, missing `registry`) were corrected; `Athlete.category` no longer claims youth categories have no sex suffix
- `ClubResult.value_raw` is never `None` any more (falls back to `value`)
- `event_mapping` now uses a relative import: building the package (`pip install .`, `uv build`, `uv lock`) failed because flit imports the package to read its version

### Changed
- The whole code base is ruff-clean and formatted with the version pinned in `uv.lock`; unused imports and an unused variable were removed
- Type annotations fixed throughout (`Path`/`str` parameters, `Optional` values, importer return type)
- Enhanced README with development setup instructions and release process guide
- Updated README with event registry, event mapping validation, and transformations quick start examples
- Updated data ingestion pipeline diagram to show validation and transformation stages
- Expanded API reference to include data quality and transformation classes/functions

## Previous Releases

- See [GitHub Releases](https://github.com/AthleticClubLyonnais/athletics-performance/releases) for historical release notes
