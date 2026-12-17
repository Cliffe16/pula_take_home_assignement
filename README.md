# Pula Take Home Assessment

An Python and SQL data pipeline that ingests messy historical district crop statistics from India (1997–2015), cleans it and prepares a  historical yield series for Area-Yield Index Insurance (AYII) pricing.

---

## Quickstart (Setup & Run in One Command)

### Prerequisites
* Python 3.11+
* [`uv`](https://docs.astral.sh/uv/) package manager

### 1. Get the Data
Download the dataset and place it in `data/raw/`:

* **Crop Production CSV:** Download `crop_production.csv` from [Crop Production in India (Kaggle)](https://www.kaggle.com/datasets/abhinand05/crop-production-in-india) and save it to:
  ```text
  data/raw/crop_production.csv
  ```

### 2. Run the Pipeline
`uv run` automatically creates the virtual environment, installs pinned dependencies from `pyproject.toml`/`uv.lock`, and executes the pipeline in one command:

```bash
uv run python -m src.pipeline
```

Running the pipeline multiple times produces identical row counts (`246,091` raw rows loaded in ~6.5 seconds on a standard laptop)

---

## Pipeline Architecture 

### Ingestion and Modelling

The pipeline follows a three-layer architecture inside DuckDB (`data/india.duckdb`) with validation of each record (`clean == fact + quarantine`):

1. **Raw Layer (`raw_crop_production`) — `src/ingest.py`**
   * Ingests `crop_production.csv` with `all_varchar=True` so that messy strings don't stop ingestion.
   * Includes lineage metadata (`_source_row_num`, `_source_file`, `_ingested_at`)

2. **Clean Layer (`stg_crop_production`, `clean_crop_production`) — `src/transform.py`**
   * Enforces a data layout check before transforming.
   * Standardizes text (strips leading/trailing whitespace, replaces non-breaking spaces `\u00a0`, collapses internal spaces, lowercases)
   * Safely casts numeric strings (stripping commas) and separates blank cells from badly formatted values via `*_cast_failed` flags.
   * Collapses exact duplicates (sorted by `_source_row_num`) and flags conflicting duplicates (same business key, different values) for quarantine rather than sropping them blindly.
   * Computes `yield_t_per_ha` with strict `NULL` vs. `0` semantics.

3. **Star Schema & Quarantine (`sql/star_schema.sql`)**
   * **Grain:** One row per `(location_id, crop_year, season_id, crop_id)`.
   * **Dimensions:** `dim_location`, `dim_crop`, and `dim_season` use deterministic `MD5` surrogate keys so IDs remain stable across reruns. `dim_location` hashes `state_name || '|' || district_name` to prevent same-named districts in different states from colliding.
   * **Fact Table (`fact_crop_production`):** Enforces a composite `PRIMARY KEY`, `FOREIGN KEY` references, and `CHECK` constraints (`>= 0`) on `area_ha`, `production_tonnes`, and `yield_t_per_ha`.
   * **Quarantine (`quarantine`):** Preserves any rows violating the Data layout rules with the rejection reason and original values

---

## Repository Structure

```text
.
├── README.md
├── AI_USAGE.md             # Declaration of AI assistance and verification
├── pyproject.toml          # Python dependencies 
├── src/
│   ├── config.py           # project paths, data layout, DQ thresholds
│   ├── ingest.py           # raw CSV ingestion
│   ├── transform.py        # Pandas transfomrations
│   └── pipeline.py         # orchestrator
├── sql/
│   └── star_schema.sql     # sql modelling
├── tests/                  # Automated unit & idempotency tests (upcoming)
├── reports/                # DQ report, unmatched districts, rice yield map (upcoming)
└── outputs/                # Exported geospatial district layer (upcoming)
```

---

## Time Spent

| Part | Target | Actual | Notes |
| :--- | :--- | :--- | :--- |
| **Part A: Ingest & Model** | ~75 min | ~100 min | Majority of time went into star-schema modeling and resolving DuckDB-specific syntax and transaction/constraint behavior |
| **Part B: Data Quality** | ~60 min | *In progress* | Next up. |
| **Part C: Geospatial** | ~60 min | *Pending* | — |
| **Part D: Production Design** | ~30–45 min | *Pending* | — |

---

## Assumptions

* **Units:** Per India's Ministry of Agriculture documentation, `Area` is assumed to be in hectares (`area_ha`), `Production` in tonnes (`production_tonnes`), and computed `yield_t_per_ha` in tonnes per hectare. Known unit anomalies are intentionally left visible for Part B's data quality checks to flag and exclude from pricing.
* **`NULL` vs. `0` Semantics:** Missing `Production` values remain `NULL` rather than being converted to `0`, because turning missing reports into zeros manufactures artificial droughts and inflates insurance premiums. Rows with `area_ha > 0` and `production_tonnes = 0` compute `yield_t_per_ha = 0.0`. Rows with `area_ha = 0` return `NULL` (undefined yield).
* **Text Standardization:** All dimension keys are lowercased with normalized whitespace to avoid duplicates.

---

## What I Would Do Next

1. **Part B — Data Quality Checks:** Implement 8+ automated data quality checks, populate `is_pricing_eligible` and `dq_flags` on `fact_crop_production`, and auto-generate `reports/dq_report.md`.
2. **Part C — Geospatial Join & Analysis:** Join districts to `geoBoundaries-IND-ADM1/ADM2` using `representative_point()` hierarchy recovery, compute district land areas in an equal-area projection (`EPSG:6933`), validate cropped area plausibility, export the 2010–2014 rice yield layer, and generate `reports/unmatched_districts.csv` and `reports/rice_yield_map.png`.
3. **Part D — Production Design & Testing:** Document the monthly multi-partner production architecture in `DESIGN.md` and add `pytest` unit tests.

---

## References & Citations

* Initial exploratory data analysis reference: [Exploratory Data Analysis — Crop Production in India (Kaggle Notebook by Himanshu Kumar)](https://www.kaggle.com/code/himanshukumar033/exploratory-data-analysis)
