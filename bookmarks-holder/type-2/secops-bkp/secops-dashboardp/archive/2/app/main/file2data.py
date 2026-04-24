# app/main/file2data.py

import os
import pandas as pd
from flask import current_app
from typing import List, Dict, Tuple

# -------------------------------------------------------------
# 1) Rollback helper: old header detector
# -------------------------------------------------------------
def read_excel_with_flexible_headers_old(xls: pd.ExcelFile, sheet_name: str) -> pd.DataFrame:
    """Fallback header detector — scans first 5 rows."""
    for header_row in range(5):
        try:
            df = pd.read_excel(xls, sheet_name=sheet_name, header=header_row)
            valid_headers = [h for h in df.columns if str(h).strip() != ""]
            if len(valid_headers) >= 2:
                return df
        except Exception as e:
            current_app.logger.warning(
                f"Header detect attempt {header_row} failed for {sheet_name}: {e}"
            )
    raise ValueError(f"Could not detect header row for sheet '{sheet_name}'")


# -------------------------------------------------------------
# 2) Utility: clean multi-index flattening artifacts
# -------------------------------------------------------------
def clean_flat_headers(columns):
    """Flatten pandas MultiIndex or tuple-like headers into simple strings."""
    cleaned = []
    for col in columns:
        # If tuple (from MultiIndex), filter out empty/unnamed parts
        if isinstance(col, tuple):
            parts = [str(c).strip() for c in col if str(c).strip() not in ("", "Unnamed: 0_level_1", 
                                                                           "Unnamed: 1_level_1", 
                                                                           "Unnamed: 7_level_1",
                                                                           "Unnamed: 8_level_1",
                                                                           "Unnamed")]
            col_str = " ".join(parts)
        else:
            col_str = str(col).strip()
        cleaned.append(col_str)
    return cleaned

# -------------------------------------------------------------
# 3) header-flexible Excel reader (primary function)
# -------------------------------------------------------------
def read_excel_with_flexible_headers(xls: pd.ExcelFile, sheet: str) -> pd.DataFrame:
    """Read VAPT sheets with optional multi-index headers."""
    try:
        df = pd.read_excel(xls, sheet_name=sheet, header=[0, 1])

        # Decide if it's a real multi-header
        lvl1 = df.columns.get_level_values(1)
        non_empty = sum([str(x).strip() not in ("", "nan") for x in lvl1])

        if non_empty >= 3:
            df.columns = clean_flat_headers(df.columns)
        else:
            df = pd.read_excel(xls, sheet_name=sheet, header=0)
            df.columns = [str(c).strip() for c in df.columns]

        df = df.dropna(how="all")
        return df

    except Exception:
        df = pd.read_excel(xls, sheet_name=sheet, header=0)
        df.columns = [str(c).strip() for c in df.columns]
        return df.dropna(how="all")

# -------------------------------------------------------------
# 4) Utility: Format month-year cells safely
# -------------------------------------------------------------
def safe_format_dates(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in df.columns:
        series = df[col]
        if series.dropna().empty:
            continue

        try:
            parsed = pd.to_datetime(series, errors="coerce", format="%b-%Y")
            # Apply only if majority parses successfully
            if parsed.notna().sum() >= len(parsed) / 2:
                df[col] = parsed.dt.strftime("%b-%Y").fillna(series)
        except Exception:
            pass

    return df.fillna("")


# -------------------------------------------------------------
# 5) Generic loader for simple Excel tables
# -------------------------------------------------------------
def load_excel_data(path: str) -> tuple[list, list]:
    if not os.path.exists(path):
        return [], []

    try:
        df = pd.read_excel(path)
        df = safe_format_dates(df)
        df.columns = [str(c).strip() for c in df.columns]
        return list(df.columns), df.to_dict(orient="records")

    except Exception as e:
        current_app.logger.error(f"Failed to load {path}: {e}")
        return [], []


# -------------------------------------------------------------
# 6) VAPT Loader — flexible, robust, multi-sheet aware
# -------------------------------------------------------------
def load_vapt_tracker(path: str, sheet: str | None) -> tuple[list, list, list, str | None]:
    """Load VAPT tracker with multi-sheet handling + flattened headers."""
    if not os.path.exists(path):
        return [], [], [], None

    try:
        xls = pd.ExcelFile(path)
        sheet_names = xls.sheet_names
        selected_sheet = sheet or (sheet_names[-1] if sheet_names else None)

        if not selected_sheet:
            return [], [], sheet_names, None

        df = read_excel_with_flexible_headers(xls, selected_sheet)

        # Flatten headers for consistent rendering
        df.columns = clean_flat_headers(df.columns)

        df = df.dropna(how="all")
        return list(df.columns), df.to_dict(orient="records"), sheet_names, selected_sheet

    except Exception as e:
        current_app.logger.error(f"Failed to load VAPT tracker: {e}")
        return [], [], [], None

