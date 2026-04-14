"""
main.py — Orchestrator for FREIGHTINFO_MARAD scraper
Dataset  : Number of Container Ships Anchored off U.S. Ports
Source   : https://www.bts.gov/freight-indicators#anchored-offshore
Frequency: Weekly  (period format YYYY-WW)
Outputs  : output/FREIGHTINFO_MARAD_DATA_YYYYMMDD.xlsx
           output/FREIGHTINFO_MARAD_META_YYYYMMDD.xlsx
           output/FREIGHTINFO_MARAD_YYYYMMDD.ZIP

Usage:
    python main.py            # scrape and save latest release
    python main.py --all      # backfill (extend as needed)
"""

import argparse
import logging
import os
import zipfile
from datetime import datetime, timezone

import openpyxl
import pandas as pd

import scraper
import mapper

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
OUTPUT_DIR    = "output"
DOWNLOADS_DIR = "downloads"
OUTPUT_PREFIX = "FREIGHTINFO_MARAD"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# File helpers
# ---------------------------------------------------------------------------
def _datestamp() -> str:
    """Return today's date as YYYYMMDD."""
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def _output_path(suffix: str, datestamp: str) -> str:
    """Build a full output path: output/PREFIX_SUFFIX_YYYYMMDD.xlsx"""
    return os.path.join(OUTPUT_DIR, f"{OUTPUT_PREFIX}_{suffix}_{datestamp}.xlsx")


def _apply_number_format(filepath: str) -> None:
    """Apply comma number format (#,##0.##) to all numeric data cells."""
    wb = openpyxl.load_workbook(filepath)
    ws = wb.active
    for row in ws.iter_rows(min_row=3, min_col=2):  # skip 2 header rows + period col
        for cell in row:
            if isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0.##"
    wb.save(filepath)


# ---------------------------------------------------------------------------
# Save DATA file
# ---------------------------------------------------------------------------
def _save_data(df: pd.DataFrame, datestamp: str) -> str:
    """
    Write the mapped DataFrame to an Excel DATA file.
    Row 0 = CODEs, Row 1 = DESCRIPTIONs, Row 2+ = period + float values.
    Returns the file path.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = _output_path("DATA", datestamp)
    df.to_excel(path, index=False, header=False)
    _apply_number_format(path)
    log.info("[main] DATA file saved → %s", path)
    return path


# ---------------------------------------------------------------------------
# Save META file
# ---------------------------------------------------------------------------
def _save_metadata(datestamp: str, next_release_date: str = "") -> str:
    """
    Write the static metadata rows to an Excel META file.
    Returns the file path.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = _output_path("META", datestamp)

    meta_rows = mapper.build_metadata_rows()
    if next_release_date:
        for row in meta_rows:
            row["NEXT_RELEASE_DATE"] = next_release_date

    pd.DataFrame(meta_rows).to_excel(path, index=False)
    log.info("[main] META file saved → %s", path)
    return path


# ---------------------------------------------------------------------------
# Create ZIP archive
# ---------------------------------------------------------------------------
def _create_zip(data_path: str, meta_path: str, datestamp: str) -> str:
    """
    Package DATA and META xlsx files into a single ZIP archive.
    Returns the ZIP file path.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    zip_path = os.path.join(OUTPUT_DIR, f"{OUTPUT_PREFIX}_{datestamp}.ZIP")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(data_path, arcname=os.path.basename(data_path))
        zf.write(meta_path, arcname=os.path.basename(meta_path))
    log.info("[main] ZIP created → %s", zip_path)
    return zip_path


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def scrape(next_release_date: str = "") -> None:
    """
    Full pipeline:
      1. scraper.fetch_data()      → raw DataFrame from BTS (file → downloads/)
      2. mapper.map_to_output()    → formatted DataFrame (2-header-row layout)
      3. _save_data()              → DATA xlsx
      4. _save_metadata()          → META xlsx
      5. _create_zip()             → ZIP archive
    """
    log.info("[main] Starting FREIGHTINFO_MARAD scrape")

    # Step 1 — fetch
    raw_df = scraper.fetch_data(downloads_dir=DOWNLOADS_DIR)
    log.info("[main] Raw data shape: %s", raw_df.shape)

    # Step 2 — map
    output_df = mapper.map_to_output(raw_df)
    log.info("[main] Output rows (incl. 2 headers): %d", len(output_df))

    datestamp = _datestamp()

    # Steps 3–5 — save
    data_path = _save_data(output_df, datestamp)
    meta_path = _save_metadata(datestamp, next_release_date=next_release_date)
    _create_zip(data_path, meta_path, datestamp)

    log.info("[main] Done.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="FREIGHTINFO_MARAD scraper")
    parser.add_argument(
        "--all",
        action="store_true",
        help="Backfill all available historical data (extend scraper as needed)",
    )
    parser.add_argument(
        "--next-release",
        default="",
        metavar="YYYY-MM-DDThh:mm:ss",
        help="UTC datetime of the next expected release (written to META file)",
    )
    args = parser.parse_args()

    if args.all:
        log.info("[main] --all flag set: running full backfill")
        # TODO: extend scraper to iterate over all available releases

    scrape(next_release_date=args.next_release)


if __name__ == "__main__":
    main()
