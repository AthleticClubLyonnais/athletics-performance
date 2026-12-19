"""Rebuild the packaged youth scoring tables from the FFA PDFs.

Usage::

    python scripts/build_youth_tables.py [PDF_DIR]

Reads ``2025-2028_pointjeunes_{bem,bef,mim,mif}.pdf`` (default: the package data
folder) and writes ``french_youth_scoring_tables_2025_2028.parquet`` next to the
package data. Anomalies of the source PDFs are printed as warnings.
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

from athletics_performance._youth_pdf import build_youth_table
from athletics_performance.scoring_tables import _FrenchYouthScoringTable


def main(argv: list[str]) -> int:
    pdf_dir = Path(argv[1]) if len(argv) > 1 else _FrenchYouthScoringTable.PDF_DIR
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        df = build_youth_table(pdf_dir)
    for item in caught:
        print(f"warning: {item.message}")
    target = _FrenchYouthScoringTable.DATA_PATH
    df.to_parquet(target, index=False)
    print(f"{len(df)} rows written to {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
