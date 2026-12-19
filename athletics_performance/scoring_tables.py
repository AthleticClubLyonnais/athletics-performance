"""
Scoring tables: abstract base and category-specific implementations.

This module provides a hierarchical system for different athletics scoring tables,
each applicable to specific athlete categories (age groups).

- `ScoringTable`: Abstract base class for all scoring tables.
- `WorldAthletics2025ScoringTable`: Official World Athletics 2025 tables (senior categories).
- `ScoringTableResolver`: Factory to select the appropriate table for an athlete's category.
"""

from __future__ import annotations

import warnings
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import Optional, Self

import pandas as pd

from .rules import normalize_sex

_SECTIONS = [
    ("M", 9, 38),
    ("M", 39, 68),
    ("M", 69, 98),
    ("M", 99, 128),
    ("M", 129, 158),
    ("M", 159, 188),
    ("M", 189, 218),
    ("M", 219, 248),
    ("M", 249, 278),
    ("M", 279, 308),
    ("M", 309, 337),
    ("M", 338, 367),
    ("M", 368, 397),
    ("M", 398, 427),
    ("W", 428, 457),
    ("W", 458, 487),
    ("W", 488, 517),
    ("W", 518, 547),
    ("W", 548, 577),
    ("W", 578, 607),
    ("W", 608, 637),
    ("W", 638, 667),
    ("W", 668, 697),
    ("W", 698, 727),
    ("W", 728, 757),
    ("W", 758, 787),
    ("W", 788, 817),
    ("W", 818, 845),
]

_DISTANCE_PREFIXES = frozenset(
    [
        "HJ",
        "PV",
        "LJ",
        "TJ",
        "SP",
        "DT",
        "HT",
        "JT",
        "WT",
        "Dec",
        "Hept",
        "Pent",
        "Pentat",
    ]
)


class ScoringTable(ABC):
    """
    Abstract base class for athletics scoring tables.

    Each subclass represents a scoring system applicable to specific athlete
    categories (age groups, gender).

    Subclasses must implement:
    - score(): Return points for a performance
    - performance_for_points(): Return required performance for a points level
    - available_events(): List available events
    """

    @property
    @abstractmethod
    def applicable_categories(self) -> frozenset[str]:
        """
        Categories (age groups) this scoring table applies to.

        Returns
        -------
        frozenset[str]
            Set of category codes (e.g., {"CA", "JU", "ES", "SE", "M", "M0", "M1", ...}).
        """
        pass

    @abstractmethod
    def score(self, sex: str, event_id: str, performance: float) -> int:
        """
        Return points for a given performance.

        Parameters
        ----------
        sex : {"M", "F"}
            Athlete sex (``"W"`` is accepted as a synonym of ``"F"``).
        event_id : str
            Event identifier (e.g., "100m", "LJ").
        performance : float
            Performance value in standard units (seconds or metres).

        Returns
        -------
        int
            Points awarded. Returns 0 if performance does not qualify.
        """
        pass

    @abstractmethod
    def performance_for_points(self, sex: str, event_id: str, points: int) -> float:
        """
        Return the minimum performance required for a given points level.

        Parameters
        ----------
        sex : {"M", "F"}
            Athlete sex (``"W"`` is accepted as a synonym of ``"F"``).
        event_id : str
            Event identifier.
        points : int
            Points level.

        Returns
        -------
        float
            Minimum performance (seconds or metres).

        Raises
        ------
        ValueError
            If no data exists for the given points level.
        """
        pass

    @abstractmethod
    def available_events(self, sex: str | None = None) -> list[str]:
        """
        List all available events.

        Parameters
        ----------
        sex : {"M", "F"}, optional
            Filter by sex. If None, return all.

        Returns
        -------
        list[str]
            Sorted list of event identifiers.
        """
        pass

    @staticmethod
    def _table_sex(sex: str | None) -> str | None:
        """Sex key used by the tables (World Athletics convention: ``M`` / ``W``).

        Accepts any spelling understood by :func:`~athletics_performance.rules.normalize_sex`;
        returns ``None`` for mixed or unknown values.

        Examples
        --------
        >>> ScoringTable._table_sex("F"), ScoringTable._table_sex("W"), ScoringTable._table_sex("Homme")
        ('W', 'W', 'M')
        >>> ScoringTable._table_sex("X") is None
        True
        """
        return {"M": "M", "F": "W"}.get(normalize_sex(sex) or "")

    @staticmethod
    def _is_time_event(event_id: str) -> bool:
        """Determine if an event is time-based (lower is better)."""
        for prefix in _DISTANCE_PREFIXES:
            if event_id.startswith(prefix):
                return False
        return True


class _TabulatedScoringTable(ScoringTable):
    """Scoring table backed by a ``sex, event, points, performance`` DataFrame.

    Each row says that *performance* (seconds or metres) is the threshold for
    *points* in *event*. A performance earns the highest points among the
    thresholds it reaches. Sex is stored with the World Athletics convention
    (``"M"`` / ``"W"``); callers may use ``"M"`` / ``"F"`` / ``"W"``.
    """

    def __init__(self, df: pd.DataFrame) -> None:
        self._df = df

    def _event_rows(self, sex: str, event_id: str) -> pd.DataFrame:
        key = self._table_sex(sex)
        return self._df[(self._df["sex"] == key) & (self._df["event"] == event_id)]

    def score(self, sex: str, event_id: str, performance: float) -> int:
        """
        Return the points for a given performance.

        Parameters
        ----------
        sex : {"M", "F"}
            Athlete sex (``"W"`` is accepted as a synonym of ``"F"``).
        event_id : str
            Event identifier (e.g., "100m", "LJ", "50mH").
        performance : float
            Performance value in standard units (seconds for time, metres for distance).

        Returns
        -------
        int
            Points. Returns 0 if the performance does not reach the lowest
            threshold, if the event is not in the table, or if *sex* is not
            ``"M"`` or ``"F"``.
        """
        event_df = self._event_rows(sex, event_id)
        if event_df.empty:
            return 0

        if self._is_time_event(event_id):
            valid = event_df[event_df["performance"] >= performance]
        else:
            valid = event_df[event_df["performance"] <= performance]

        if valid.empty:
            return 0

        return int(valid["points"].max())

    def performance_for_points(self, sex: str, event_id: str, points: int) -> float:
        """
        Return the minimum performance required for a given points level.

        Parameters
        ----------
        sex : {"M", "F"}
            Athlete sex.
        event_id : str
            Event identifier.
        points : int
            Points level.

        Returns
        -------
        float
            Performance threshold (time in seconds or distance in metres).

        Raises
        ------
        ValueError
            If no data exists for the given points.
        """
        row = self._event_rows(sex, event_id)
        row = row[row["points"] == points]

        if row.empty:
            raise ValueError(
                f"No performance data for {sex} {event_id} at {points} points."
            )

        return float(row.iloc[0]["performance"])

    def available_events(self, sex: str | None = None) -> list[str]:
        """
        List all available events.

        Parameters
        ----------
        sex : {"M", "F"}, optional
            Filter by sex. If None, returns all.

        Returns
        -------
        list[str]
            Sorted list of event identifiers.
        """
        df = self._df
        if sex is not None:
            df = df[df["sex"] == self._table_sex(sex)]
        return sorted(df["event"].unique().tolist())


class WorldAthletics2025ScoringTable(_TabulatedScoringTable):
    """
    Official World Athletics 2025 scoring tables.

    Applicable to senior categories: CA (16–17), JU (18–19), ES (20–22),
    SE (23–34), and M (35+, broken down into 5-year brackets: M0, M1, ..., M9).

    Parameters
    ----------
    df : pd.DataFrame
        Loaded table with columns: sex, event, points, performance.
    """

    # Senior categories for which WA tables apply
    _APPLICABLE = frozenset(
        [
            "CA",
            "JU",
            "ES",
            "SE",
            "M",
            "M0",
            "M1",
            "M2",
            "M3",
            "M4",
            "M5",
            "M6",
            "M7",
            "M8",
            "M9",
        ]
    )

    DATA_PATH = (
        Path(__file__).parent / "data" / "world_athletics_scoring_tables_2025.parquet"
    )
    PDF_PATH = (
        Path(__file__).parent / "data" / "World_Athletics_Scoring_Tables_2025.pdf"
    )

    @property
    def applicable_categories(self) -> frozenset[str]:
        """World Athletics tables apply to all senior categories."""
        return self._APPLICABLE

    @classmethod
    def build_from_pdf(cls, pdf_path: Optional[Path] = None) -> None:
        """
        Parse World Athletics PDF and save as parquet.

        Run once to generate the lookup table. Subsequent imports use load().

        Parameters
        ----------
        pdf_path : Path, optional
            Path to PDF. Defaults to PDF_PATH.
        """
        import pdfplumber

        if pdf_path is None:
            pdf_path = cls.PDF_PATH

        records = []

        with pdfplumber.open(pdf_path) as pdf:
            for sex, start_page, end_page in _SECTIONS:
                for page_num in range(start_page - 1, end_page):
                    page = pdf.pages[page_num]
                    page_records = cls._parse_page(page, sex)
                    records.extend(page_records)

        if not records:
            raise ValueError("No scoring table data extracted from PDF")

        df = pd.DataFrame(records, columns=["sex", "event", "points", "performance"])
        df.drop_duplicates(
            subset=["sex", "event", "points"], keep="first", inplace=True
        )
        df["points"] = df["points"].astype("int16")
        df["performance"] = df["performance"].astype("float32")

        cls.DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(cls.DATA_PATH, index=False)

    @classmethod
    def load(cls) -> WorldAthletics2025ScoringTable:
        """
        Load scoring tables from parquet into memory.

        Returns
        -------
        WorldAthletics2025ScoringTable
            Ready-to-use instance.

        Raises
        ------
        FileNotFoundError
            If parquet file does not exist.
        """
        if not cls.DATA_PATH.exists():
            raise FileNotFoundError(
                f"Parquet file not found at {cls.DATA_PATH}. "
                "Run WorldAthletics2025ScoringTable.build_from_pdf() first."
            )
        df = pd.read_parquet(cls.DATA_PATH)
        return cls(df)

    def performance_for_points(self, sex: str, event_id: str, points: int) -> float:
        """
        Return the minimum performance required for a given points level.

        Parameters
        ----------
        sex : {"M", "F"}
            Athlete sex (``"W"`` is accepted as a synonym of ``"F"``).
        event_id : str
            Event identifier.
        points : int
            World Athletics points level.

        Returns
        -------
        float
            Performance threshold (time in seconds or distance in metres).

        Raises
        ------
        ValueError
            If no performance data exists for the given points or higher.
        """
        event_df = self._event_rows(sex, event_id)
        mask = event_df["points"] == points
        row = event_df[mask]

        if row.empty:
            next_rows = event_df[event_df["points"] > points].sort_values("points")
            if next_rows.empty:
                raise ValueError(
                    f"No performance data for {sex} {event_id} at {points} points or above."
                )
            row = next_rows.iloc[[0]]

        return float(row.iloc[0]["performance"])

    @classmethod
    def _parse_page(cls, page, sex: str) -> list[tuple]:
        """
        Parse a single PDF page and extract (sex, event, points, performance) records.

        Parameters
        ----------
        page : pdfplumber.PDF.pages[i]
            A pdfplumber page object.
        sex : {"M", "F"}
            Athlete sex (``"W"`` is accepted as a synonym of ``"F"``).

        Returns
        -------
        list[tuple]
            List of (sex, event_id, points, performance_float) tuples.
        """
        words = page.extract_words(x_tolerance=3, y_tolerance=3)
        if not words:
            return []

        lines = cls._group_lines(words)
        if not lines:
            return []

        header_line_idx = None
        for i, line in enumerate(lines):
            if any(w["text"] == "Points" for w in line):
                header_line_idx = i
                break

        if header_line_idx is None:
            return []

        try:
            columns = cls._parse_header_columns(lines[header_line_idx])
        except Exception:
            return []

        records = []
        for line in lines[header_line_idx + 1 :]:
            try:
                row_data = cls._assign_to_columns(line, columns)
                points_str = row_data.get("Points")
                if points_str is None:
                    continue

                try:
                    points = int(points_str)
                except (ValueError, TypeError):
                    continue

                for col in columns:
                    event_id = col["name"]
                    if event_id == "Points":
                        continue

                    perf_str = row_data.get(event_id)
                    if perf_str is None or perf_str in ("-", "–", ""):
                        continue

                    try:
                        perf_float = cls._parse_performance(perf_str)
                        records.append((sex, event_id, points, perf_float))
                    except (ValueError, TypeError):
                        continue
            except Exception:
                continue

        return records

    @staticmethod
    def _group_lines(words: list[dict], y_tolerance: float = 3.0) -> list[list[dict]]:
        """
        Group words into lines by y-coordinate.

        Parameters
        ----------
        words : list[dict]
            List of word dicts from pdfplumber.
        y_tolerance : float
            Tolerance in pixels for grouping consecutive words into the same line.

        Returns
        -------
        list[list[dict]]
            List of lines, each containing words sorted left-to-right.
        """
        if not words:
            return []

        lines = []
        current_line = []
        current_y = None

        for word in sorted(words, key=lambda w: w["top"]):
            if current_y is None or abs(word["top"] - current_y) <= y_tolerance:
                current_line.append(word)
                if current_y is None:
                    current_y = word["top"]
            else:
                if current_line:
                    lines.append(sorted(current_line, key=lambda w: w["x0"]))
                current_line = [word]
                current_y = word["top"]

        if current_line:
            lines.append(sorted(current_line, key=lambda w: w["x0"]))

        return lines

    @staticmethod
    def _parse_header_columns(
        header_words: list[dict], gap_threshold: float = 5.0
    ) -> list[dict]:
        """
        Parse column headers from header line, merging compound event names.

        Compound event names like "200m sh" appear as two adjacent words with small gaps (~2px).
        Words within gap_threshold (px) horizontally are merged with '_'.

        Parameters
        ----------
        header_words : list[dict]
            Words from the header line, already sorted left-to-right.
        gap_threshold : float
            Maximum x-gap (px) between consecutive words to merge them.
            Default ~5px to merge compound names but not separate columns (gap ~25-35px).

        Returns
        -------
        list[dict]
            List of column dicts: {"name": event_id, "x_mid": float, "x0": float, "x1": float}
        """
        columns = []
        i = 0

        while i < len(header_words):
            col_name = header_words[i]["text"].rstrip(
                "."
            )  # Remove trailing dots (e.g., "Hept." → "Hept")
            col_x0 = header_words[i]["x0"]
            col_x1 = header_words[i]["x1"]

            j = i + 1
            while j < len(header_words):
                gap = header_words[j]["x0"] - col_x1
                if gap < gap_threshold:
                    word_text = header_words[j]["text"].rstrip(".")
                    col_name += "_" + word_text
                    col_x1 = header_words[j]["x1"]
                    j += 1
                else:
                    break

            col_mid = (col_x0 + col_x1) / 2.0
            # Normalize event name: replace dots with nothing, commas with nothing
            col_name = col_name.replace(
                ",", ""
            )  # Remove commas from event names like "10,000m"
            columns.append(
                {"name": col_name, "x_mid": col_mid, "x0": col_x0, "x1": col_x1}
            )
            i = j

        return columns

    @staticmethod
    def _assign_to_columns(line_words: list[dict], columns: list[dict]) -> dict:
        """
        Assign words in a data line to their column by proximity to column centers.

        Parameters
        ----------
        line_words : list[dict]
            Words from a data line, already sorted left-to-right.
        columns : list[dict]
            Column definitions with "name" and "x_mid".

        Returns
        -------
        dict
            Mapping of column name → word text (first word found for each column).
        """
        row_data = {}

        for word in line_words:
            word_mid = (word["x0"] + word["x1"]) / 2.0
            nearest_col = min(columns, key=lambda c: abs(c["x_mid"] - word_mid))
            col_name = nearest_col["name"]

            if col_name not in row_data:
                row_data[col_name] = word["text"]

        return row_data

    @staticmethod
    def _parse_performance(perf_str: str) -> float:
        """
        Convert a performance string to float seconds or metres.

        Handles:
        - Decimal: "9.58", "8.95"
        - MM:SS.cc: "1:30.25", "2:45.50"
        - H:MM:SS.cc: "1:02:45.50"

        Parameters
        ----------
        perf_str : str
            Raw performance string.

        Returns
        -------
        float
            Performance in standard units (seconds or metres).
        """
        s = perf_str.strip().replace(",", ".")

        if ":" in s:
            parts = s.split(":")
            seconds = float(parts[-1])
            minutes = int(parts[-2])
            hours = int(parts[0]) if len(parts) == 3 else 0
            return hours * 3600 + minutes * 60 + seconds

        return float(s)


class ScoringTableResolver:
    """
    Factory to resolve and select the appropriate scoring table for an athlete category.

    Currently supports:
    - World Athletics 2025 (senior categories: CA, JU, ES, SE, M, M0–M9)
    - Placeholders for youth categories (BE, MI)
    """

    _tables: dict[str, ScoringTable] = {}
    _defaults_loaded: bool = False

    @classmethod
    def register(cls, table: ScoringTable) -> None:
        """Register a scoring table."""
        for category in table.applicable_categories:
            cls._tables[category] = table

    @classmethod
    def get(cls, category: str) -> ScoringTable | None:
        """
        Get the scoring table for a given category.

        Parameters
        ----------
        category : str
            Category code with optional sex suffix (e.g., "CA", "CAM", "JU", "SEM", "BE", "BEF", "MI", "MIM").
            Sex suffixes ("M" for male, "F" for female) are stripped automatically.

        Returns
        -------
        ScoringTable or None
            The applicable scoring table, or None if not available.
        """
        cls._ensure_defaults()
        # Strip sex suffix if present (last char is M or F)
        if category and category[-1] in ("M", "F"):
            base_category = category[:-1]
        else:
            base_category = category
        return cls._tables.get(base_category)

    @classmethod
    def _ensure_defaults(cls) -> None:
        """Register the packaged tables the first time a table is requested.

        Parsing the youth PDFs takes several seconds, so it is deferred until
        :meth:`get` is first called instead of happening at import time.
        """
        if cls._defaults_loaded:
            return
        cls._defaults_loaded = True
        _init_scoring_tables()


class _FrenchYouthScoringTable(_TabulatedScoringTable):
    """Base of the FFA "points jeunes" tables (2025-2028), one subclass per category.

    The data ships as a parquet file (``sex, event, points, performance`` per
    category, in seconds and metres), built once from the FFA PDFs by
    ``scripts/build_youth_tables.py``. Points go from 1 to 50.
    """

    CATEGORY: str = ""
    DATA_PATH = (
        Path(__file__).parent / "data" / "french_youth_scoring_tables_2025_2028.parquet"
    )
    PDF_DIR = Path(__file__).parent / "data"

    @property
    def applicable_categories(self) -> frozenset[str]:
        """The single age category of this table."""
        return frozenset([self.CATEGORY])

    @classmethod
    def load(cls) -> Self:
        """Load the table of this category from the packaged parquet file.

        Raises
        ------
        FileNotFoundError
            If the parquet file is missing (see ``scripts/build_youth_tables.py``).
        """
        if not cls.DATA_PATH.exists():
            raise FileNotFoundError(
                f"Parquet file not found at {cls.DATA_PATH}. "
                "Run scripts/build_youth_tables.py to generate it from the FFA PDFs."
            )
        df = pd.read_parquet(cls.DATA_PATH)
        df = df[df["category"] == cls.CATEGORY].drop(columns="category")
        return cls(df.reset_index(drop=True))

    @classmethod
    def build_from_pdfs(cls, pdf_dir: Optional[Path] = None) -> Self:
        """Parse the FFA PDFs directly (maintenance; ``load`` is the normal path).

        Parameters
        ----------
        pdf_dir : Path, optional
            Folder holding ``2025-2028_pointjeunes_{bem,bef,mim,mif}.pdf``.
            Defaults to the package data folder.
        """
        from ._youth_pdf import build_youth_table

        df = build_youth_table(pdf_dir or cls.PDF_DIR)
        df = df[df["category"] == cls.CATEGORY].drop(columns="category")
        return cls(df.reset_index(drop=True))


class BEYouthScoringTable(_FrenchYouthScoringTable):
    """
    French youth scoring table for the BE category (benjamins, 12-13 years old).

    Points (1 to 50) per performance level, for boys and girls, from the FFA
    "points jeunes" 2025-2028 tables. Event ids follow the World Athletics
    convention (``"50m"``, ``"50mH"``, ``"HJ"``, ``"2000mW"``, ``"4x60m"``...).

    Examples
    --------
    >>> table = BEYouthScoringTable.load()
    >>> table.score("M", "50m", 6.32)
    50
    >>> table.score("F", "LJ", 5.0) > 0
    True
    """

    CATEGORY = "BE"


class MIYouthScoringTable(_FrenchYouthScoringTable):
    """
    French youth scoring table for the MI category (minimes, 14-15 years old).

    Same layout as :class:`BEYouthScoringTable`.

    Examples
    --------
    >>> MIYouthScoringTable.load().score("M", "50m", 5.93)
    50
    """

    CATEGORY = "MI"


def _init_scoring_tables() -> None:
    """Register the packaged scoring tables (World Athletics, BE and MI youth).

    A table whose data cannot be loaded is skipped with a warning rather than
    breaking the others.
    """
    builders: list[tuple[str, Callable[[], ScoringTable]]] = [
        ("World Athletics 2025", WorldAthletics2025ScoringTable.load),
        ("BE youth", BEYouthScoringTable.load),
        ("MI youth", MIYouthScoringTable.load),
    ]
    for label, build in builders:
        try:
            ScoringTableResolver.register(build())
        except Exception as exc:  # noqa: BLE001 - one bad table must not hide the others
            warnings.warn(
                f"Scoring table '{label}' unavailable: {exc}",
                RuntimeWarning,
                stacklevel=2,
            )


# Backward compatibility: ScoringTables alias for WorldAthletics2025ScoringTable
ScoringTables = WorldAthletics2025ScoringTable
