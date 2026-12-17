from pathlib import Path
import duckdb
import logging

logger = logging.getLogger(__name__)

def ingest_csv(con, csv_path):
    # Check if file exists first
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing raw file: {csv_path}")

    # Wrap the ingestion script in a transaction block to roll back the database in case of failure
    con.execute("BEGIN TRANSACTION;")
    try:
        con.execute("DROP TABLE IF EXISTS raw_crop_production;")
        # Ingest columns as varchar to void dirty values
        con.execute(
            f"""
            CREATE TABLE raw_crop_production AS
            SELECT
                ROW_NUMBER() OVER () AS _source_row_num,
                '{csv_path}' AS _source_file,
                CURRENT_TIMESTAMP AS _ingested_at,
                *
            FROM read_csv('{file_path}', header=true, all_varchar=true);
            """
            )
        con.execute("COMMIT;")
    except Exception:
        con.execute("ROLLBACK;")
        raise

    row_count = con.execute("SELECT COUNT(*) FROM raw_crop_production;").fetchone()[0]
    logger.info("Ingested %d raw rows from %s", row_count, csv_path.name)
    return row_count
        







