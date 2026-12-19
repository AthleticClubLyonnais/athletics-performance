"""Athletics performance management, scoring and club-dashboard tooling.

``athletics_performance`` models athletes, clubs, events and performances,
resolves event names across languages, computes World Athletics / youth
scoring points, and turns SI-FFA exports plus a club-records workbook into
the data behind a club performance dashboard (see :mod:`.siffa`,
:mod:`.club_records`, :mod:`.privacy`, :mod:`.manual_entries`).
"""

from pathlib import Path
from .athlete import Athlete
from .club import Club, DEPARTMENT_TO_LIGUE
from .baseathle import (
    BaseAthleQuery,
    BaseAthleResult,
    fetch_base_athle,
    months_ago,
    parse_base_athle_page,
    to_siffa_rows,
    write_siffa_csv,
)
from .club_membership import ClubMembership
from .club_records import (
    BeatenRelayRecord,
    ClubRecord,
    RelayAnalysis,
    RelayResult,
    analyze_relays,
    read_records_workbook,
    records_workbook_date,
    records_workbook_name,
    relay_team_sex,
    unverified_records_report,
)
from .diagnostics import Diagnostics
from .event import Event, EVENT_CATALOG
from .event_mapping import (
    load_event_overrides,
    resolve_event_with_overrides,
    validate_event_mapping,
    apply_event_mapping,
)
from .events import EventRegistry
from .formatting import format_result, normalize_label
from .manual_entries import ManualEntries, read_manual_entries
from .performance import Performance
from .performance_catalogue import PerformanceCatalogue
from .privacy import Exclusions
from .rules import (
    AGE_CATEGORIES,
    MASTERS_CATEGORIES,
    SEX_LABELS,
    is_wind_legal,
    masters_bracket,
    normalize_sex,
    siffa_masters_bracket,
)
from .scoring_tables import (
    BEYouthScoringTable,
    MIYouthScoringTable,
    ScoringTable,
    ScoringTableResolver,
    ScoringTables,
    WorldAthletics2025ScoringTable,
)
from .outdoor import (
    OutdoorHistory,
    OutdoorResult,
    build_outdoor_results,
    course_label,
    week_highlights,
)
from .siffa import (
    STANDARD_EVENTS,
    ClubHistory,
    ClubSections,
    ClubResult,
    build_club_results,
    parse_siffa_value,
    read_siffa_exports,
)
from .transformations import (
    Correction,
    TransformationRule,
    CorrectionRecord,
    load_transformation_rules,
    identify_performances,
    apply_correction,
    apply_transformations,
    save_corrections_manifest,
    load_corrections_manifest,
    report_transformations,
    verify_reproducibility,
)
from .visualizations import (
    PerformanceVisualizer,
    export_to_html,
    export_individual_html,
)

__description__ = "Athletics performance scoring and conversion tools"

with open(
    Path(__file__).parent.resolve() / "VERSION",
    encoding="utf-8",
) as version_file:
    __version__ = version_file.read().strip()

__all__ = [
    "BaseAthleQuery",
    "BaseAthleResult",
    "fetch_base_athle",
    "months_ago",
    "parse_base_athle_page",
    "to_siffa_rows",
    "write_siffa_csv",
    "AGE_CATEGORIES",
    "BeatenRelayRecord",
    "STANDARD_EVENTS",
    "ClubHistory",
    "ClubSections",
    "ClubRecord",
    "ClubResult",
    "OutdoorHistory",
    "OutdoorResult",
    "Diagnostics",
    "Exclusions",
    "MASTERS_CATEGORIES",
    "ManualEntries",
    "RelayAnalysis",
    "RelayResult",
    "analyze_relays",
    "build_club_results",
    "format_result",
    "is_wind_legal",
    "SEX_LABELS",
    "masters_bracket",
    "normalize_sex",
    "normalize_label",
    "build_outdoor_results",
    "course_label",
    "parse_siffa_value",
    "week_highlights",
    "read_manual_entries",
    "read_records_workbook",
    "records_workbook_date",
    "records_workbook_name",
    "read_siffa_exports",
    "relay_team_sex",
    "siffa_masters_bracket",
    "unverified_records_report",
    "Athlete",
    "Club",
    "ClubMembership",
    "Event",
    "EventRegistry",
    "Performance",
    "PerformanceCatalogue",
    "apply_event_mapping",
    "load_event_overrides",
    "resolve_event_with_overrides",
    "validate_event_mapping",
    "BEYouthScoringTable",
    "MIYouthScoringTable",
    "ScoringTable",
    "ScoringTables",
    "ScoringTableResolver",
    "WorldAthletics2025ScoringTable",
    "EVENT_CATALOG",
    "DEPARTMENT_TO_LIGUE",
    "Correction",
    "TransformationRule",
    "CorrectionRecord",
    "load_transformation_rules",
    "identify_performances",
    "apply_correction",
    "apply_transformations",
    "save_corrections_manifest",
    "load_corrections_manifest",
    "report_transformations",
    "verify_reproducibility",
    "PerformanceVisualizer",
    "export_to_html",
    "export_individual_html",
]
