import logging
import sys
import duckdb
from src.config import DB_PATH, RAW_CSV_PATH, STAR_SCHEMA_SQL
from src.ingest import ingest_csv
from src.transform import clean_df
from src.dq import run_dq_checks

logger = logging.getLogger(__name__)


def save_table(con, table_name, df):
    """Load a pandas DataFrame into DuckDB"""
    con.register("tmp_df", df)
    try:
        # CREATE OR REPLACE is atomic in DuckDB, so a transaction statement is not needed
        con.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM tmp_df;")
    finally:
        con.unregister("tmp_df")


def run_pipeline(db_path=DB_PATH, csv_path=RAW_CSV_PATH, sql_path=STAR_SCHEMA_SQL):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Starting pipeline | csv=%s | db=%s", csv_path.name, db_path.name)

    with duckdb.connect(str(db_path)) as con:
        # Load Raw CSV 
        raw_rows = ingest_csv(con, csv_path)

        # Standardize and detect duplicates in pandas
        raw_df = con.execute("SELECT * FROM raw_crop_production;").fetchdf()
        stg_df, cleaned_df = clean_df(raw_df)

        save_table(con, "stg_crop_production", stg_df)
        save_table(con, "clean_crop_production", cleaned_df)

        # Build star schema and quarantine bad records with SQL constraints
        con.execute(sql_path.read_text(encoding="utf-8"))

        # Check row count
        clean_rows = con.execute("SELECT COUNT(*) FROM clean_crop_production;").fetchone()[0]
        fact_rows = con.execute("SELECT COUNT(*) FROM fact_crop_production;").fetchone()[0]
        quarantine_rows = con.execute("SELECT COUNT(*) FROM quarantine;").fetchone()[0]
        # Run DQ checks, update fact flags and generate DQ report
        dq_counts = run_dq_checks(con)

        if clean_rows != fact_rows + quarantine_rows:
            raise RuntimeError(
                f"Row mismatch: clean={clean_rows}, fact={fact_rows}, quarantine={quarantine_rows}"
            )

    counts = {
        "raw": raw_rows,
        "clean": clean_rows,
        "fact": fact_rows,
        "quarantine": quarantine_rows,
        "pricing_eligible": dq_counts["pricing_eligible"],
    }
    logger.info("Pipeline finished | %s", counts)
    return counts


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    try:
        run_pipeline()
    except Exception:
        logger.exception("Pipeline failed")
