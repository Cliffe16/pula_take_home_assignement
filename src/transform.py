import logging
import numpy as np
import pandas as pd
from src.config import KEY_COLUMNS, REQUIRED_RAW_COLUMNS

logger = logging.getLogger(__name__)

def validate_raw_schema(raw_df):
    """Initial file check to confirm the data exists and the schema has not drifted"""
    missing = [col for col in REQUIRED_RAW_COLUMNS if col not in raw_df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    if raw_df.empty:
        raise ValueError("Raw dataset has 0 rows")


def clean_text(series):
    """Standardize whitespace and casing"""
    s = series.fillna("").astype(str)
    s = s.str.replace("\u00a0", " ", regex=False).str.strip()
    s = s.str.replace(r"\s+", " ", regex=True).str.lower()
    s = s.replace("", None)
    return s


def clean_number_text(series):
    """Strip commas, whitespace before numeric type casting"""
    s = series.fillna("").astype(str)
    s = s.str.replace("\u00a0", " ", regex=False).str.strip()
    s = s.str.replace(",", "", regex=False)
    s = s.replace("", None)
    return s


def clean_df(raw_df):
    # Validate data before doing any transformations
    validate_raw_schema(raw_df)

    # Sort by original row number so deduplication is repeatable
    df = raw_df.sort_values("_source_row_num").copy()

    # Preserve raw numeric strings for data lineage and data quality reports
    df["_raw_crop_year"] = df["Crop_Year"]
    df["_raw_area"] = df["Area"]
    df["_raw_production"] = df["Production"]

    # Standardize text fields
    df["state_name"] = clean_text(df["State_Name"])
    df["district_name"] = clean_text(df["District_Name"])
    df["season"] = clean_text(df["Season"]).str.replace(" ", "_", regex=False)
    df["crop"] = clean_text(df["Crop"])

    # Cast numbers safely and separate blank cells from corrupt strings 
    year_text = clean_number_text(df["Crop_Year"])
    area_text = clean_number_text(df["Area"])
    prod_text = clean_number_text(df["Production"])

    df["crop_year"] = pd.to_numeric(year_text, errors="coerce")
    df["area_ha"] = pd.to_numeric(area_text, errors="coerce")
    df["production_tonnes"] = pd.to_numeric(prod_text, errors="coerce")

    df["_year_cast_failed"] = year_text.notna() & df["crop_year"].isna()
    df["_area_cast_failed"] = area_text.notna() & df["area_ha"].isna()
    df["_prod_cast_failed"] = prod_text.notna() & df["production_tonnes"].isna()

    cast_failures = int(
        (df["_year_cast_failed"] | df["_area_cast_failed"] | df["_prod_cast_failed"]).sum()
    )
    if cast_failures > 0:
        logger.warning("Detected %d rows with uncastable numeric values", cast_failures)

    keep_cols = [
        "_source_row_num",
        "_source_file",
        "_ingested_at",
        "state_name",
        "district_name",
        "crop_year",
        "season",
        "crop",
        "area_ha",
        "production_tonnes",
        "_raw_crop_year",
        "_raw_area",
        "_raw_production",
        "_year_cast_failed",
        "_area_cast_failed",
        "_prod_cast_failed",
    ]
    df = df[keep_cols]

    # Identify duplicates 
    cols = [
        "state_name",
        "district_name",
        "crop_year",
        "season",
        "crop",
        "area_ha",
        "production_tonnes",
        "_year_cast_failed",
        "_area_cast_failed",
        "_prod_cast_failed",
    ]
    df["_is_exact_duplicate"] = df.duplicated(subset=cols, keep="first")

    exact_dupe_count = int(df["_is_exact_duplicate"].sum())
    if exact_dupe_count > 0:
        logger.info("Collapsing %d exact duplicate rows", exact_dupe_count)

    # Keep full staging copy to report collapsed duplicates later
    stg_df = df.copy()
    cleaned_df = df[~df["_is_exact_duplicate"]].copy()

    # Flag conflicting duplicates (same grain, different values) 
    cleaned_df["_is_conflicting_duplicate"] = False
    has_all_keys = cleaned_df[KEY_COLUMNS].notna().all(axis=1)
    conflicts = cleaned_df[has_all_keys].duplicated(subset=KEY_COLUMNS, keep=False)
    cleaned_df.loc[has_all_keys, "_is_conflicting_duplicate"] = conflicts

    conflict_count = int(cleaned_df["_is_conflicting_duplicate"].sum())
    if conflict_count > 0:
        logger.warning(
            "Flagged %d rows involved in conflicting duplicate keys for quarantine",
            conflict_count,
        )

    # Calculate yields safely without transforming NULLs to 0
    cleaned_df["yield_t_per_ha"] = np.nan
    valid_yield = (cleaned_df["area_ha"] > 0) & (cleaned_df["production_tonnes"] >= 0)
    cleaned_df.loc[valid_yield, "yield_t_per_ha"] = (
        cleaned_df.loc[valid_yield, "production_tonnes"]
        / cleaned_df.loc[valid_yield, "area_ha"]
    )

    return stg_df, cleaned_df
