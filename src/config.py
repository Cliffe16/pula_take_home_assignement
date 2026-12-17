import os
from pathlib import Path

# Resolve the repo root dynamically from this file's location 
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
SQL_DIR = PROJECT_ROOT / "sql"
REPORTS_DIR = PROJECT_ROOT / "reports"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"

# input/output paths 
DB_PATH = Path(os.getenv("INDIA_DB_PATH", DATA_DIR / "india.duckdb"))
RAW_CSV_PATH = Path(os.getenv("INDIA_RAW_CSV", RAW_DIR / "crop_production.csv"))
ADM1_GEOJSON_PATH = Path(os.getenv("ADM1_PATH", RAW_DIR / "geoBoundaries_adm1.geojson"))
ADM2_GEOJSON_PATH = Path(os.getenv("ADM2_PATH", RAW_DIR / "geoBoundaries_adm2.geojson"))

STAR_SCHEMA_SQL = SQL_DIR / "star_schema.sql"

# Deliverable report & export paths
DQ_REPORT_PATH = REPORTS_DIR / "dq_report.md"
UNMATCHED_DISTRICTS_PATH = REPORTS_DIR / "unmatched_districts.csv"
RICE_MAP_PATH = REPORTS_DIR / "rice_yield_map.png"
DISTRICT_LAYER_PATH = OUTPUTS_DIR / "rice_yield_2010_2014.gpkg"

REQUIRED_RAW_COLUMNS = [
    "_source_row_num",
    "_source_file",
    "_ingested_at",
    "State_Name",
    "District_Name",
    "Crop_Year",
    "Season",
    "Crop",
    "Area",
    "Production",
]

KEY_COLUMNS = ["state_name", "district_name", "crop_year", "season", "crop"]

# India's 6 official agricultural seasons normalized to lowercase with underscores
VALID_SEASONS = ["kharif", "rabi", "whole_year", "summer", "winter", "autumn"]
MIN_VALID_YEAR = 1950
MAX_VALID_YEAR = 2026

# Crops reported in non-tonne units in India's Ministry of Agriculture dataset
UNIT_MISMATCH_CROPS = ["coconut", "cotton(lint)", "jute", "mesta"]

# Conservative upper agronomic ceilings (tonnes/ha) used as a safety net when MAD == 0
# (Per-crop Modified Z-Score covers all other crops automatically)
MAX_PLAUSIBLE_YIELD_T_HA = {
    "rice": 15.0,
    "wheat": 12.0,
    "maize": 20.0,
    "sugarcane": 180.0,
    "potato": 60.0,
    "banana": 100.0,
    "onion": 60.0,
}

# Outlier & circuit-breaker settings
MODIFIED_Z_THRESHOLD = 3.5
MIN_ROWS_FOR_Z_SCORE = 10
CIRCUIT_BREAKER_PCT = 15.0  # Promote WARN -> BLOCK if >15% of rows fail one rule

SOURCE_CRS = "EPSG:4326"      # Raw WGS84 degrees
EQUAL_AREA_CRS = "EPSG:6933"  # World Cylindrical Equal Area (meters -> hectares)
SINGLE_SEASON_AREA_LIMIT_PCT = 100.0
