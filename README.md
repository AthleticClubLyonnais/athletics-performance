# athletics-performance

[![PyPI version](https://img.shields.io/pypi/v/athletics-performance.svg)](https://pypi.org/project/athletics-performance/)
[![Test and Lint](https://github.com/AthleticClubLyonnais/athletics-performance/workflows/Test%20and%20Lint/badge.svg)](https://github.com/AthleticClubLyonnais/athletics-performance/actions)
[![Documentation](https://github.com/AthleticClubLyonnais/athletics-performance/workflows/Build%20Documentation/badge.svg)](https://github.com/AthleticClubLyonnais/athletics-performance/actions)

A Python library for managing athletics results data — athletes, clubs, events, performances, and scoring tables — following a normalised relational model.

Generic and usable by any athletics club; it was originally developed for the **Athletic Club du Lyonnais (ACL)**.

## Features

### Core Data Models
- **Athlete & Club Models** — Immutable dataclasses with automatic category computation and department/league derivation
- **Event Catalog** — Pre-configured events with measurement types (time/distance)
- **Event Registry** — Multilingual event synonym resolution (French, English, World Athletics codes)
- **Performance Records** — Normalised performance data with automatic year-of-season computation
- **Performance Catalogue** — Query, filter, rank, and analyze collections of performances
- **Membership Tracking** — Track athlete club membership with active/inactive status

### Data Quality & Transformation
- **Event Mapping Validation** — Detect unrecognized events and validate raw→silver mappings
- **Silver Layer Transformations** — Declarative YAML-based data corrections with full audit trail and reproducibility guarantee
- **Transformation Manifests** — Track all corrections (who/what/when/why) in audit-ready format

### Performance Visualization & Analysis
- **Interactive Charts** — Plotly-based visualizations with hover tooltips, zoom, pan, filtering
- **Multiple Chart Types** — Progression, distribution, rankings, heatmaps, time series, dashboards
- **HTML Export** — Self-contained files that work in any browser with no dependencies
- **Responsive Design** — Works on desktop, tablet, and mobile devices

### Scoring & Analytics
- **World Athletics Scoring Tables** — Official 2025 scoring table lookup system stored as parquet
- **French Youth Categories** — BE and MI points tables (FFA 2025-2028, 1 to 50 points) in the same format as the World Athletics ones

### Club Dashboards (SI-FFA)
- **SI-FFA exports** — validated reading of club exports, attachment of every line to a club event (`read_siffa_exports`, `build_club_results`, `ClubResult`)
- **athle.fr results base** — read the public results of a club back to a date (`fetch_base_athle`, `months_ago`), laid out like a SI-FFA export (`to_siffa_rows`, `write_siffa_csv`)
- **Club records** — records workbook reader, relay record detection, verification report (`read_records_workbook`, `analyze_relays`)
- **Manual entries & GDPR** — results typed by hand, opt-out by licence (`read_manual_entries`, `Exclusions`)
- **Rules** — wind limit, masters brackets, athletics season (`is_wind_legal`, `masters_bracket`, `Performance.season_of`)

### Data Ingestion & Storage
- **Performance Importers** — Extensible framework for importing from athle.fr and other sources
- **Flexible Storage** — Local filesystem or AWS S3 storage for performance databases
- **Medallion Architecture** — Bronze/silver/gold layered data processing with full lineage
- **Duplicate Handling** — Smart strategies for managing duplicate imports (skip, replace, error, keep)

## Installation

```bash
pip install athletics_performance            # core
pip install "athletics_performance[s3]"      # + AWS S3 storage backend (boto3, s3fs)
```

Requires Python 3.13+. The package ships its data files (World Athletics 2025
scoring tables, event registry, French youth tables) and is typed (`py.typed`).

Importing the package is cheap (< 1 s): scoring tables are loaded on first use.

### Examples and notebook

- [`examples/`](examples/) — runnable scripts (scoring, club dashboard) on synthetic data
- [`notebooks/performance_baseathle.ipynb`](notebooks/performance_baseathle.ipynb) — reading the athle.fr results base (offline on fictitious pages; an optional cell downloads live with `ATHLE_LIVE=1`)
- [`notebooks/club_dashboard.ipynb`](notebooks/club_dashboard.ipynb) — step-by-step tour of the SI-FFA / club-records modules

### Scoring data

Scoring tables ship as parquet files (`sex, event, points, performance`, in seconds and
metres), so nothing is parsed at import time:

- World Athletics 2025 (senior categories), built from the official PDF;
- FFA "points jeunes" 2025-2028 (BE and MI, 1 to 50 points), built from the four FFA PDFs by
  `scripts/build_youth_tables.py`. Two typos of the official PDFs (non-monotonic values for
  16/17 points on BEF 2000 m walk and 23/24 points on MIF 1000 m) are kept as published and
  reported as warnings by the script.

Sex is `"M"` / `"F"` everywhere (`"W"`, `"Homme"`, `"Femme"`... are accepted on input;
`"X"` is the mixed code of relays).

## Quick Start

### Athlete Management

```python
from athletics_performance import Athlete

# Create an athlete
athlete = Athlete(
    licence="5038216",
    last_name="Brunet",
    first_name="Julien",
    yob=1992,
    sex="M"
)

print(athlete.full_name)           # "Julien Brunet"
print(athlete.category(yos=2026))  # "SEM" (age category)
```

### Club Management

```python
from athletics_performance import Club, DEPARTMENT_TO_LIGUE

# Create a club
club = Club(club_id="075901", name="AC Exemple")

# Automatically derived attributes
print(club.dept_code)    # "075"
print(club.ligue_code)   # "I-F"
print(club.ligue_name)   # "Île-de-France"

# Access department-to-league mapping
print(DEPARTMENT_TO_LIGUE["075"])  # ("I-F", "Île-de-France")
```

### Club Membership

```python
from datetime import date
from athletics_performance import ClubMembership

# Track athlete club membership
membership = ClubMembership(
    athlete_id="5038216",
    club_id="075901",
    start_date=date(2022, 1, 1),
    end_date=None  # Still active
)

print(membership.is_active())  # True
```

### Events

```python
from athletics_performance import Event, EVENT_CATALOG

# Create a custom event
event = Event(
    event_id="100m",
    name="100 mètres",
    measurement="time",
    unit="s"
)

# Access pre-configured event catalog
sprint = EVENT_CATALOG["100m"]
jump = EVENT_CATALOG["LJ"]  # Long jump

print(jump.measurement)  # "distance"
print(jump.unit)         # "m"
```

### Event Registry

Normalize event names from various sources (athle.fr French names, World Athletics codes, etc.) to canonical event IDs:

```python
from athletics_performance import EventRegistry

registry = EventRegistry()

# Resolve event synonyms to canonical IDs
registry.resolve("longueur")       # French → "long_jump"
registry.resolve("LJ")             # World Athletics code → "long_jump"
registry.resolve("long jump")      # English → "long_jump"

# Get event metadata
metadata = registry.get_metadata("long_jump")
print(metadata.measurement)        # "distance"
print(metadata.unit)               # "m"
print(metadata.world_athletics_id) # "LJ"

# Check if event is recognized
if "100m" in registry:
    print("100m is registered")
```

### Silver Layer Transformations

Selectively correct performances during bronze→silver conversion with full reproducibility and audit trail:

```python
from athletics_performance import (
    load_transformation_rules,
    apply_transformations,
    save_corrections_manifest,
    verify_reproducibility,
)
import pandas as pd

# Load bronze data (raw, immutable)
df_bronze = pd.read_parquet("data/bronze/performances.parquet")

# Define transformation rules in YAML
yaml_rules = """
transformations:
  - rule_id: "fix_date_typo"
    description: "Fix year typo in import batch"
    applies_to:
      selector: "perf_ids"
      values: ["perf_001", "perf_002"]
    corrections:
      - field: "date"
        new_value: "2026-03-15"
    metadata:
      reviewer: "John Doe"

  - rule_id: "fix_timing_error"
    description: "Fix timing system error (divide by 10)"
    applies_to:
      selector: "condition"
      match:
        - field: "location"
          equals: "Paris"
        - field: "result_value"
          gt: 50
    corrections:
      - field: "result_value"
        operation: "divide"
        operand: 10.0
    metadata:
      reviewer: "Jane Smith"
"""

# Load and apply rules
rules = load_transformation_rules(yaml_rules)
df_silver, manifest = apply_transformations(df_bronze, rules)

# Verify reproducibility (same input + rules = identical output)
assert verify_reproducibility(df_bronze, rules, df_silver)

# Save results
df_silver.to_parquet("data/silver/performances.parquet")
save_corrections_manifest(manifest, "data/silver/corrections_manifest.parquet")

# Audit trail is preserved: who modified what, when, why
print(manifest[["rule_id", "perf_id", "field", "old_value", "new_value", "reviewer"]])
```

Key benefits:
- **Immutable Bronze** — Raw data never modified, stored for lineage
- **Reproducible Transformations** — Apply same rules to get identical results
- **Full Audit Trail** — Track every correction with reviewer, date, source document
- **Declarative Rules** — Define corrections in YAML, stored with data (not in git)
- **Flexible Selection** — Target specific performances or match complex conditions

See [guide_transformations.rst](docs/guide_transformations.rst) for complete workflow documentation.

### Performance Visualization

Interactive Plotly-based charts with HTML export for comprehensive performance analysis:

```python
from athletics_performance import PerformanceVisualizer, export_to_html
import pandas as pd

# Load performance data
df = pd.read_parquet("data/silver/performances.parquet")

# Create visualizer
viz = PerformanceVisualizer(df)

# Create multiple visualizations
figures = {
    "Athlete Progression": viz.athlete_progression("A001", "100m"),
    "Performance Distribution": viz.performance_distribution("100m"),
    "Top Rankings": viz.ranking_chart("100m", top_n=10),
    "Event Matrix": viz.event_performance_matrix(),
    "Category Analysis": viz.category_analysis("100m"),
    "Statistics Dashboard": viz.statistics_dashboard("100m"),
    "Season Comparison": viz.season_comparison("A001", "100m"),
    "Multi-Athlete Comparison": viz.multi_athlete_timeseries(
        ["A001", "A002", "A003"], "100m"
    ),
}

# Export to interactive HTML dashboard
export_to_html(
    figures,
    "analysis.html",
    title="Performance Analysis Dashboard"
)
```

Available charts:
- **Athlete Progression**: Line chart of personal bests over time
- **Performance Distribution**: Histogram or box plot of athlete distribution
- **Time Series**: Compare multiple athletes' performances over time
- **Event Matrix**: Heatmap of athlete × event performance grid
- **Ranking Charts**: Horizontal bar chart ranking athletes
- **Category Analysis**: Box plots comparing performance across age categories/clubs
- **Statistics Dashboard**: Multi-panel summary with distribution and stats
- **Season Comparison**: Bar chart of year-over-year improvement

All visualizations are interactive (hover for details, click to filter, zoom/pan). Export as self-contained HTML files that work in any browser with no dependencies.

See [guide_visualizations.rst](docs/guide_visualizations.rst) for complete documentation.

### Club Dashboard Data (SI-FFA)

```python
from athletics_performance import (
    Diagnostics, Exclusions, analyze_relays, build_club_results,
    read_records_workbook, read_siffa_exports,
)

diag = Diagnostics()
rows = read_siffa_exports("data/perfs", diag)                       # one CSV per club and season
records = read_records_workbook("data/club_records_latest.xlsx", diag)  # club records
events = list(dict.fromkeys(r.event for r in records))
history = build_club_results(rows, events, diag)                     # list[ClubResult]

exclusions = Exclusions("data/exclusions_licences.txt", history.results)
relays = analyze_relays(history.results, records, exclusions=exclusions)
print(len(history.results), "results,", len(relays.events), "relay record(s) beaten")

perf = history.results[0].to_performance()                           # regular Performance
```

Without SI-FFA access, the public results of athle.fr give the same table for the last months:

```python
from athletics_performance import build_club_results, fetch_base_athle, months_ago

history = fetch_base_athle("075901", since=months_ago(3))      # your FFA club number
rows = history.to_siffa_rows(club_id="075901")                  # SI-FFA layout
results = build_club_results(rows).results
```

See `docs/guide_club_dashboard.rst`.

### Performance Records

```python
from datetime import date
from athletics_performance import Athlete, Event, Performance

athlete = Athlete(licence="5038216", last_name="Brunet", first_name="Julien", yob=1992, sex="M")
event = Event(event_id="100m", name="100 mètres", measurement="time", unit="s")

# Create performance with object references
perf = Performance(
    perf_id="P1",
    date=date(2026, 3, 15),
    result_value=12.34,
    measurement="time",
    unit="s",
    athlete=athlete,
    event=event,
    club_id_snapshot="075901",
    category_snapshot="SEM",
)

print(perf.result_value)  # 12.34
print(perf.yos)           # 2026 (year of season)

# Or create with raw IDs
perf2 = Performance(
    perf_id="P2",
    date=date(2026, 4, 10),
    result_value=12.10,
    measurement="time",
    unit="s",
    athlete_id="5038216",
    event_id="100m",
)
```

### Performance Catalogue

```python
from datetime import date
from athletics_performance import Performance, PerformanceCatalogue

# Create a collection of performances
p1 = Performance(perf_id="P1", date=date(2026, 3, 15), result_value=12.34,
                 measurement="time", unit="s", athlete_id="A1", event_id="100m")
p2 = Performance(perf_id="P2", date=date(2026, 4, 10), result_value=11.90,
                 measurement="time", unit="s", athlete_id="A2", event_id="100m")

cat = PerformanceCatalogue([p1, p2])

# Collection operations
print(len(cat))                    # 2
print(cat.record())                # Best performance (11.90)
print(cat.by_athlete_id("A1"))    # Performances by A1

# Chaining operations
filtered = cat.by_event_id("100m").by_athlete_id("A1")

# Statistics
cat.mean_result()  # Average result
cat.median_result() # Median result
```

### World Athletics Scoring Tables

```python
from athletics_performance import ScoringTables

# Load the pre-built scoring tables
tables = ScoringTables.load()

# Look up points for a performance
points = tables.lookup(sex="M", event="100m", performance=12.34)
print(points)  # World Athletics points for 12.34s in men's 100m
```

### Data Ingestion from athle.fr

Import performance data from the French athletics federation website:

```python
from athletics_performance.importers import AthleFrImporter
from athletics_performance.storage import LocalDataStore

# Setup storage (local or S3)
store = LocalDataStore('/data/athletics')

# Create importer
importer = AthleFrImporter(data_store=store)

# Import performances for a club
importer.import_to_parquet(
    club_id="075901",           # your FFA club ID
    season=2026,
    handle_duplicates="skip"    # Skip if already imported
)

# Load and inspect
df = importer.load_from_parquet('athle_fr_performances.parquet')
print(f"Imported {len(df)} performances")

# Add computed scores
def add_scores(df):
    df['wa_points'] = df['performance'].apply(compute_world_athletics_points)
    return df

importer.apply_transformation(
    'athle_fr_performances.parquet',
    add_scores,
    'athle_fr_performances_scored.parquet'
)
```

### Medallion Architecture: Bronze → Silver → Gold

Organize performances across data layers for reproducibility and auditability:

```python
from athletics_performance.medallion import PerformanceMedallion

medallion = PerformanceMedallion(store)

# Bronze: Save raw imported data
medallion.save_bronze(raw_df, 'ac_exemple_april_2026')

# Silver: Process with transformations (dedupe, score, clean)
medallion.process_pipeline(
    bronze_name='ac_exemple_april_2026',
    silver_name='ac_exemple_april_2026_processed',
    transformations=[
        lambda df: df.drop_duplicates(subset=['perf_id']),
        lambda df: df.assign(score=df['perf'].apply(compute_score)),
        lambda df: df[df['score'].notna()],  # Remove invalid scores
    ]
)

# Gold: Create analytics-ready aggregations
def club_records(df):
    """Best performance per event."""
    return df.loc[df.groupby('event_name')['result_value'].idxmin()]

medallion.analytics_pipeline(
    silver_name='ac_exemple_april_2026_processed',
    gold_name='ac_exemple_records',
    aggregation_func=club_records
)

# Load analytics data for dashboards
records = medallion.load_gold('ac_exemple_records')
```

## Storage & Configuration

Store performance databases outside the package, with support for local or cloud storage:

```python
from athletics_performance.storage import LocalDataStore, S3DataStore

# Local storage (development)
local_store = LocalDataStore('/data/athletics')

# AWS S3 (cloud/team collaboration)
s3_store = S3DataStore(
    bucket='my-bucket',
    prefix='performances',
    region_name='eu-west-1'
)
```

Or configure via environment variables:

```bash
export ATHLETICS_STORAGE_TYPE=s3
export ATHLETICS_S3_BUCKET=my-bucket
export ATHLETICS_S3_PREFIX=performances
```

See [STORAGE_CONFIGURATION.md](STORAGE_CONFIGURATION.md) for complete configuration guide and [ARCHITECTURE_RECOMMENDATIONS.md](ARCHITECTURE_RECOMMENDATIONS.md) for data engineering best practices.

## API Reference

### Core Classes

| Class | Purpose |
|-------|---------|
| **Athlete** | Immutable athlete record with licence, name, birth year, sex, and age-category computation |
| **Club** | Club information with automatic department and league derivation |
| **Event** | Event definition with measurement type (time/distance) and unit (s/m) |
| **Performance** | Single performance record with athlete, event, result, and date |
| **PerformanceCatalogue** | Ordered collection of Performance objects with filtering, ranking, and statistics |
| **ClubMembership** | Track athlete membership in a club with active/inactive status |
| **ScoringTables** | World Athletics 2025 scoring table lookups |

### Data Ingestion & Storage

| Class | Purpose |
|-------|---------|
| **PerformanceImporter** | Abstract base class for importing performances from external sources |
| **AthleFrImporter** | Concrete importer for athle.fr French athletics federation website |
| **DataStore** | Abstract storage backend interface |
| **LocalDataStore** | Local filesystem storage backend |
| **S3DataStore** | AWS S3 storage backend for cloud deployments |
| **PerformanceMedallion** | Medallion architecture manager (bronze/silver/gold layers) |

### Data Quality & Transformations

| Class/Function | Purpose |
|--------|---------|
| **Correction** | Single field correction specification (value, operation, operand) |
| **TransformationRule** | Complete rule with selector, corrections, and audit metadata |
| **CorrectionRecord** | Audit record of applied correction (who/what/when/why) |
| **load_transformation_rules()** | Parse transformation rules from YAML |
| **identify_performances()** | Select performances by perf_ids or complex conditions |
| **apply_transformations()** | Apply all rules to bronze data, return silver + manifest |
| **verify_reproducibility()** | Verify same bronze + rules = identical silver |
| **save_corrections_manifest()** | Save audit trail to parquet |
| **load_corrections_manifest()** | Load audit trail from parquet |
| **report_transformations()** | Generate human-readable correction summary |

### Performance Visualization

| Class/Function | Purpose |
|--------|---------|
| **PerformanceVisualizer** | Main class for creating interactive Plotly visualizations |
| **athlete_progression()** | Line chart of athlete's personal bests over time |
| **performance_distribution()** | Box plot or histogram of performance distribution |
| **multi_athlete_timeseries()** | Compare multiple athletes' performances over time |
| **event_performance_matrix()** | Heatmap of athlete × event performance grid |
| **ranking_chart()** | Horizontal bar chart ranking athletes |
| **category_analysis()** | Box plots by age category or club |
| **statistics_dashboard()** | Multi-panel summary with charts and statistics |
| **season_comparison()** | Bar chart of year-over-year progression |
| **export_to_html()** | Export multiple figures to interactive HTML dashboard |
| **export_individual_html()** | Export single figure to HTML file |

### Constants

| Name | Purpose |
|------|---------|
| **EVENT_CATALOG** | Pre-configured dictionary of standard athletics events |
| **DEPARTMENT_TO_LIGUE** | Mapping from French department codes to league codes and names |

## System Architecture

### Data Model

```
athletes
  ├─ licence (PK)
  ├─ last_name
  ├─ first_name
  ├─ yob (year of birth)
  └─ sex ("F" or "M")

clubs
  ├─ club_id (PK, 6 chars)
  ├─ name
  ├─ dept_code (derived)
  ├─ ligue_code (derived)
  └─ ligue_name (derived)

events
  ├─ event_id (PK)
  ├─ name
  ├─ measurement ("time" or "distance")
  └─ unit ("s" or "m")

memberships
  ├─ athlete_id (FK → athletes)
  ├─ club_id (FK → clubs)
  ├─ start_date
  └─ end_date (nullable)

performances
  ├─ perf_id (PK)
  ├─ athlete_id (FK → athletes)
  ├─ event_id (FK → events)
  ├─ date
  ├─ result_value
  ├─ measurement ("time" or "distance")
  ├─ unit ("s" or "m")
  ├─ venue
  ├─ club_id_snapshot
  ├─ category_snapshot
  └─ notes
```

### Data Ingestion Pipeline

```
External Source (athle.fr)
       ↓
PerformanceImporter (fetch & parse)
       ↓
Local/S3 Storage (data_store)
       ↓
  Bronze Layer (raw, immutable)
       ↓
Validate Event Mappings
  ├─ Detect unrecognized events
  └─ Apply custom mappings
       ↓
Silver Layer Transformations
  ├─ Load transformation rules (YAML)
  ├─ Target specific performances (perf_ids or conditions)
  ├─ Apply corrections (replacement, divide, multiply)
  ├─ Generate audit manifest (who/what/when/why)
  └─ Verify reproducibility
       ↓
  Silver Layer (corrected, audited)
       ↓
   Aggregations (records, rankings)
       ↓
    Gold Layer (analytics-ready)
       ↓
PerformanceCatalogue / Visualization
```

For detailed architecture information, see [ARCHITECTURE_RECOMMENDATIONS.md](ARCHITECTURE_RECOMMENDATIONS.md)

## Development

### Setup

```bash
# Clone repository
git clone https://github.com/AthleticClubLyonnais/athletics-performance.git
cd athletics-performance

# Install development environment (Python 3.13+)
uv sync --all-groups
uv run pre-commit install
```

### Running Tests

```bash
# Run all tests (unit tests, doctests, examples, notebook) with coverage
uv run pytest --cov=athletics_performance --cov-report=term

# Skip the slow tests (Jupyter kernel)
uv run pytest -m "not slow"

# Check that athle.fr still has the layout the parser expects (downloads one page)
uv run pytest -m network tests/test_baseathle.py

# Run a specific test file
uv run pytest tests/test_athlete.py

# Run tests matching a pattern
uv run pytest -k "category"
```

### Code Quality

```bash
# Lint code
uv run ruff check athletics_performance tests examples

# Format code
uv run ruff format athletics_performance tests examples

# Check formatting without changing
uv run ruff format --check athletics_performance tests examples

# Static typing
uv run mypy
```

### Documentation

```bash
# Build documentation locally
cd docs
uv run sphinx-autobuild . _build/html

# Then visit http://localhost:8000
```

### Common Tasks

```bash
# Run all pre-commit checks
uv run pre-commit run --all-files

# Run tests, lint, and format
task test
task pre-commit

# Build the package and validate its metadata
uv build
uv run twine check dist/*
```

## Release Process

### Creating a Release

1. **Prepare changes** on your branch
2. **Create PR** and merge to `main`
3. **Create a git tag** matching `v*`:
   ```bash
   git tag v1.0.0
   git push origin v1.0.0
   ```

4. **GitHub Actions automatically**:
   - Runs all tests and linting checks
   - Builds the distribution
   - Publishes to [PyPI](https://pypi.org/project/athletics_performance/)
   - Deploys documentation to GitHub Pages

### Version Management

- Versions are determined by git tags (e.g., `v1.0.0`)
- The publish workflow writes the tag into `athletics_performance/VERSION` before building, so the file should not be edited manually
- Follow [Semantic Versioning](https://semver.org/) for tag names

See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed contribution guidelines and [CHANGELOG.md](CHANGELOG.md) for release history.

## Testing

The repository includes unit tests and light integration tests:

```bash
# Run with coverage report
uv run pytest --cov=athletics_performance --cov-report=html

# View coverage report
open htmlcov/index.html
```

## Documentation

Full documentation is available at the project's documentation site (built from `docs/`).

Generated via Sphinx with numpydoc-style docstrings.

## License

This project is licensed under the [ACL License](LICENSE.txt).

## Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on:

- Setting up your development environment
- Running tests and pre-commit checks
- Creating feature branches and pull requests
- Release procedures and tagging conventions
