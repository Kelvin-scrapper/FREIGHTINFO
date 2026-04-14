"""
mapper.py — Data transformation for FREIGHTINFO_MARAD

BTS crosstab layout (from downloaded xlsx):
  Col 0 : "Current Date - Week" (single metadata cell)
  Col 1 : "Date Week Tool Tip"  — week-end date, filled only on West rows
  Col 2 : "Indicator breakout"  — region label: West | East | Gulf
  Col 3+: values, diagonal — each week occupies its own column

Rows come in groups of 3 (West → East → Gulf) starting at row 2.
"""

import json
import logging
import os
from datetime import date, datetime

import pandas as pd

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Column headers (source of truth: headers.json)
# ---------------------------------------------------------------------------
_HEADERS_FILE = os.path.join(os.path.dirname(__file__), "headers.json")
with open(_HEADERS_FILE, encoding="utf-8") as _fh:
    COLUMN_HEADERS: dict = json.load(_fh)

_CODE_ORDER: list[str] = COLUMN_HEADERS["codes"][1:]   # East, West, Gulf

_REGION_TO_CODE: dict[str, str] = {
    "east": "USA.CONTAINERSHIP_PORT_REGION_EAST.W",
    "west": "USA.CONTAINERSHIP_PORT_REGION_WEST.W",
    "gulf": "USA.CONTAINERSHIP_PORT_REGION_GULF.W",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def parse_period(value) -> str:
    """Date value → YYYY-WW (ISO week of the reporting date)."""
    if isinstance(value, (datetime, date)):
        d = value if isinstance(value, date) else value.date()
    else:
        for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d/%m/%Y", "%Y%m%d"):
            try:
                d = datetime.strptime(str(value).strip(), fmt).date()
                break
            except ValueError:
                continue
        else:
            raise ValueError(f"Cannot parse date: {value!r}")
    iso_year, iso_week, _ = d.isocalendar()
    return f"{iso_year}-{iso_week:02d}"


def parse_value(raw) -> float | None:
    """Cell value → float, or None for blank / NA."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    text = str(raw).strip().upper()
    if text in ("", "NA", "N/A", "NAN", "-"):
        return None
    try:
        return float(text.replace(",", ""))
    except ValueError:
        log.warning("[WARN] Cannot parse value: %r", raw)
        return None


def _row_value(row: pd.Series) -> float | None:
    """Return the first non-NaN numeric value from cols 3 onwards."""
    for v in row.iloc[3:]:
        parsed = parse_value(v)
        if parsed is not None:
            return parsed
    return None


# ---------------------------------------------------------------------------
# Core mapping
# ---------------------------------------------------------------------------
def map_to_output(raw_df: pd.DataFrame) -> pd.DataFrame:
    """
    Transform the BTS diagonal crosstab into the AfricaAI two-header-row format.

    Output:
      Row 0  → series CODEs
      Row 1  → series DESCRIPTIONs
      Row 2+ → [YYYY-WW, east_float, west_float, gulf_float]
    """
    rows = []

    # Data starts at row 2; date appears in col 1 only on the West row.
    # Iterate over rows where col 1 is a non-null date (the West anchor row).
    for i, date_val in raw_df.iloc[2:, 1].items():
        if pd.isna(date_val):
            continue

        try:
            period = parse_period(date_val)
        except ValueError as exc:
            log.warning("[WARN] Skipping — %s", exc)
            continue

        region_vals: dict[str, float | None] = {}

        # Collect West / East / Gulf from this row and the next two
        for offset in range(3):
            idx = i + offset
            if idx not in raw_df.index:
                break
            region = str(raw_df.at[idx, 2]).strip().lower()
            code = _REGION_TO_CODE.get(region)
            if code:
                region_vals[code] = _row_value(raw_df.iloc[raw_df.index.get_loc(idx)])

        rows.append([period] + [region_vals.get(c) for c in _CODE_ORDER])

    if not rows:
        raise ValueError("[mapper] No data rows extracted — check raw file layout.")

    log.info("[mapper] %d weeks mapped", len(rows))

    return pd.DataFrame([
        COLUMN_HEADERS["codes"],
        COLUMN_HEADERS["descriptions"],
        *rows,
    ])


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------
def build_metadata_rows() -> list[dict]:
    rows = []
    for code, desc in zip(COLUMN_HEADERS["codes"][1:], COLUMN_HEADERS["descriptions"][1:]):
        rows.append({
            "CODE":              code,
            "DESCRIPTION":      desc,
            "FREQUENCY":        "Weekly",
            "UNIT":             "Number of ships",
            "SOURCE_NAME":      "MARAD Office of Policy and Plans analysis of IHS AIS live data",
            "SOURCE_URL":       "https://www.bts.gov/freight-indicators#anchored-offshore",
            "DATASET":          "FREIGHTINFO_MARAD",
            "NEXT_RELEASE_DATE": "",
        })
    return rows
