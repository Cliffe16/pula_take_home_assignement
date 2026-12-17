import logging
from datetime import datetime
import pandas as pd
from src.config import *

logger = logging.getLogger(__name__)


def build_sql_rules():
    """Return the centralized list of Rule-as-Data SQL checks across all DQ dimensions."""
    return [
        # 1. UNIQUENESS (Audit of exact duplicates already collapsed in transform.py)
        {
            "check_id": "DQ_01_EXACT_DUPLICATES",
            "dimension": "Uniqueness",
            "rule": "Exact duplicate rows collapsed deterministically after text cleaning",
            "severity": "INFO",
            "action": "FIX",
            "targets_fact": False,
            "sql": """
                SELECT _source_row_num, state_name, district_name, crop_year, season, crop, area_ha, production_tonnes
                FROM stg_crop_production
                WHERE _is_exact_duplicate = TRUE
            """,
            "params": [],
        },
        # 2. UNIQUENESS (Conflicting duplicates quarantined in star_schema.sql)
        {
            "check_id": "DQ_02_CONFLICTING_DUPLICATES",
            "dimension": "Uniqueness",
            "rule": "Same (state, district, year, season, crop) with conflicting area or production",
            "severity": "WARN",
            "action": "EXCLUDE",
            "targets_fact": False,
            "sql": """
                SELECT _source_row_num, state_name, district_name, crop_year, season, crop, area_ha, production_tonnes
                FROM quarantine
                WHERE quarantine_reason LIKE '%conflicting_duplicate_key%'
            """,
            "params": [],
        },
        # 3. COMPLETENESS & TYPE SAFETY (Other structural quarantine records)
        {
            "check_id": "DQ_03_STRUCTURAL_VIOLATIONS",
            "dimension": "Completeness / Valid Values",
            "rule": "Missing required key, uncastable numeric string, or negative quantity",
            "severity": "WARN",
            "action": "EXCLUDE",
            "targets_fact": False,
            "sql": """
                SELECT _source_row_num, quarantine_reason, state_name, district_name, crop_year, crop, _raw_area, _raw_production
                FROM quarantine
                WHERE quarantine_reason NOT LIKE '%conflicting_duplicate_key%'
            """,
            "params": [],
        },
        # 4. COMPLETENESS (Missing production kept as NULL, excluded from yield pricing)
        {
            "check_id": "DQ_04_NULL_PRODUCTION",
            "dimension": "Completeness",
            "rule": "Production is NULL (kept as NULL, never coerced to 0; excluded from yield pricing)",
            "severity": "WARN",
            "action": "EXCLUDE",
            "targets_fact": True,
            "sql": """
                SELECT f._source_row_num, l.state_name, l.district_name, f.crop_year, s.season_name, c.crop_name, f.area_ha, f.production_tonnes
                FROM fact_crop_production f
                JOIN dim_location l ON f.location_id = l.location_id
                JOIN dim_season   s ON f.season_id   = s.season_id
                JOIN dim_crop     c ON f.crop_id     = c.crop_id
                WHERE f.production_tonnes IS NULL
            """,
            "params": [],
        },
        # 5. VALID VALUES (Season belongs to India's controlled season list)
        {
            "check_id": "DQ_05_INVALID_SEASON",
            "dimension": "Valid Values",
            "rule": f"Season must be in {VALID_SEASONS}",
            "severity": "WARN",
            "action": "EXCLUDE",
            "targets_fact": True,
            "sql": """
                SELECT f._source_row_num, l.state_name, l.district_name, f.crop_year, s.season_name, c.crop_name, f.area_ha, f.production_tonnes
                FROM fact_crop_production f
                JOIN dim_location l ON f.location_id = l.location_id
                JOIN dim_season   s ON f.season_id   = s.season_id
                JOIN dim_crop     c ON f.crop_id     = c.crop_id
                WHERE NOT list_contains(?, s.season_name)
            """,
            "params": [VALID_SEASONS],
        },
        # 6. VALID VALUES (Crop year inside valid historical window)
        {
            "check_id": "DQ_06_INVALID_YEAR",
            "dimension": "Valid Values",
            "rule": f"Crop year must be between {MIN_VALID_YEAR} and {MAX_VALID_YEAR}",
            "severity": "WARN",
            "action": "EXCLUDE",
            "targets_fact": True,
            "sql": """
                SELECT f._source_row_num, l.state_name, l.district_name, f.crop_year, s.season_name, c.crop_name, f.area_ha, f.production_tonnes
                FROM fact_crop_production f
                JOIN dim_location l ON f.location_id = l.location_id
                JOIN dim_season   s ON f.season_id   = s.season_id
                JOIN dim_crop     c ON f.crop_id     = c.crop_id
                WHERE f.crop_year < ? OR f.crop_year > ?
            """,
            "params": [MIN_VALID_YEAR, MAX_VALID_YEAR],
        },
        # 7. CONSISTENCY (Physically impossible: harvest > 0 on zero planted area)
        {
            "check_id": "DQ_07_ZERO_AREA_WITH_PROD",
            "dimension": "Consistency",
            "rule": "area_ha = 0 while production_tonnes > 0 (physically impossible)",
            "severity": "WARN",
            "action": "EXCLUDE",
            "targets_fact": True,
            "sql": """
                SELECT f._source_row_num, l.state_name, l.district_name, f.crop_year, s.season_name, c.crop_name, f.area_ha, f.production_tonnes
                FROM fact_crop_production f
                JOIN dim_location l ON f.location_id = l.location_id
                JOIN dim_season   s ON f.season_id   = s.season_id
                JOIN dim_crop     c ON f.crop_id     = c.crop_id
                WHERE f.area_ha = 0 AND f.production_tonnes > 0
            """,
            "params": [],
        },
        # 8. CONSISTENCY (Zero production on positive area: genuine drought OR disguised NULL)
        {
            "check_id": "DQ_08_ZERO_PROD_WITH_AREA",
            "dimension": "Consistency",
            "rule": "area_ha > 0 and production_tonnes = 0 (verify total crop failure vs. disguised NULL)",
            "severity": "WARN",
            "action": "FLAG",
            "targets_fact": True,
            "sql": """
                SELECT f._source_row_num, l.state_name, l.district_name, f.crop_year, s.season_name, c.crop_name, f.area_ha, f.production_tonnes
                FROM fact_crop_production f
                JOIN dim_location l ON f.location_id = l.location_id
                JOIN dim_season   s ON f.season_id   = s.season_id
                JOIN dim_crop     c ON f.crop_id     = c.crop_id
                WHERE f.area_ha > 0 AND f.production_tonnes = 0
            """,
            "params": [],
        },
        # 9. STATISTICAL PLAUSIBILITY (Known non-tonne unit crops)
        {
            "check_id": "DQ_09_UNIT_MISMATCH_CROP",
            "dimension": "Statistical Plausibility",
            "rule": f"Non-tonne unit crops ({', '.join(UNIT_MISMATCH_CROPS)}) excluded from tonne-based yield pricing",
            "severity": "WARN",
            "action": "EXCLUDE",
            "targets_fact": True,
            "sql": """
                SELECT f._source_row_num, l.state_name, l.district_name, f.crop_year, s.season_name, c.crop_name, f.area_ha, f.production_tonnes, ROUND(f.yield_t_per_ha, 2) AS yield_t_per_ha
                FROM fact_crop_production f
                JOIN dim_location l ON f.location_id = l.location_id
                JOIN dim_season   s ON f.season_id   = s.season_id
                JOIN dim_crop     c ON f.crop_id     = c.crop_id
                WHERE list_contains(?, c.crop_name)
            """,
            "params": [UNIT_MISMATCH_CROPS],
        },
    ]

def make_result(rule, failed_df, total_rows):
    """Build a uniform check-result dictionary and evaluate the adaptive circuit breaker."""
    failed_count = len(failed_df)
    failed_pct = round((failed_count / total_rows) * 100, 3) if total_rows > 0 else 0.0

    # Adaptive circuit breaker: if a huge share of rows fails a WARN rule all at
    # once, promote it to BLOCK so we catch upstream unit/schema drift immediately.
    severity = rule["severity"]
    if severity == "WARN" and failed_pct > CIRCUIT_BREAKER_PCT:
        severity = "BLOCK"

    if failed_count == 0:
        status = "PASS"
    elif severity == "BLOCK":
        status = "BLOCK"
    else:
        status = "WARN" if severity == "WARN" else "INFO"

    samples = failed_df.head(5).to_dict(orient="records")
    row_nums = failed_df["_source_row_num"].tolist() if failed_count > 0 else []

    result = {
        "check_id": rule["check_id"],
        "dimension": rule["dimension"],
        "rule": rule["rule"],
        "severity": severity,
        "action": rule["action"],
        "targets_fact": rule["targets_fact"],
        "status": status,
        "failed_count": failed_count,
        "failed_pct": failed_pct,
        "samples": samples,
    }
    return result, row_nums


def run_sql_rule(con, rule, total_rows):
    failed_df = con.execute(rule["sql"], rule["params"]).fetchdf()
    return make_result(rule, failed_df, total_rows)


def run_yield_outlier_check(con, total_rows):
    """
    Per-crop upper-tail yield spike detector
    """
    df = con.execute(
        """
        SELECT
            f._source_row_num,
            l.state_name,
            l.district_name,
            f.crop_year,
            s.season_name,
            c.crop_name,
            f.area_ha,
            f.production_tonnes,
            f.yield_t_per_ha
        FROM fact_crop_production f
        JOIN dim_location l ON f.location_id = l.location_id
        JOIN dim_season   s ON f.season_id   = s.season_id
        JOIN dim_crop     c ON f.crop_id     = c.crop_id
        WHERE f.yield_t_per_ha IS NOT NULL
          AND NOT list_contains(?, c.crop_name)
        """,
        [UNIT_MISMATCH_CROPS],
    ).fetchdf()

    outlier_frames = []

    for crop_name, group in df.groupby("crop_name"):
        ceiling = MAX_PLAUSIBLE_YIELD_T_HA.get(crop_name)
        median_y = group["yield_t_per_ha"].median()
        mad = (group["yield_t_per_ha"] - median_y).abs().median()

        is_outlier = pd.Series(False, index=group.index)

            # Primary detector: upper-tail Modified Z-Score (only when sample is large enough and MAD > 0)
        if len(group) >= MIN_ROWS_FOR_Z_SCORE and mad > 0:
            # Signed Modified Z-Score: only values ABOVE median are positive,
            # so low-yield droughts are never caught by this threshold.
            mod_z = 0.6745 * (group["yield_t_per_ha"] - median_y) / mad
            is_outlier = is_outlier | (mod_z > MODIFIED_Z_THRESHOLD)

        # Safety net: biological/agronomic ceiling (also covers MAD == 0 cases)
        if ceiling is not None:
            is_outlier = is_outlier | (group["yield_t_per_ha"] > ceiling)

        flagged = group[is_outlier].copy()
        if not flagged.empty:
            flagged["crop_median_yield"] = round(median_y, 2)
            flagged["yield_t_per_ha"] = flagged["yield_t_per_ha"].round(2)
            outlier_frames.append(flagged)

    if outlier_frames:
        outliers_df = pd.concat(outlier_frames, ignore_index=True)
        outliers_df = outliers_df.sort_values("yield_t_per_ha", ascending=False)
    else:
        outliers_df = pd.DataFrame(columns=["_source_row_num"])

    rule = {
        "check_id": "DQ_10_UPPER_YIELD_OUTLIER",
        "dimension": "Statistical Plausibility",
        "rule": f"Upper-tail per-crop yield spike (Modified Z > {MODIFIED_Z_THRESHOLD} or above agronomic ceiling)",
        "severity": "WARN",
        "action": "EXCLUDE",
        "targets_fact": True,
    }
    return make_result(rule, outliers_df, total_rows)


def apply_flags_and_build_view(con, flags_by_row, excluded_rows):
    """
    Persist DQ flags onto fact_crop_production and create the curated pricing view.
    """
    records = []
    for row_num, flag_list in flags_by_row.items():
        records.append({
            "_source_row_num": row_num,
            "dq_flags": "|".join(flag_list),
            "is_pricing_eligible": row_num not in excluded_rows,
        })

    con.execute("BEGIN TRANSACTION;")
    try:
        # Reset flags first so running DQ checks standalone stays idempotent
        con.execute("UPDATE fact_crop_production SET dq_flags = '', is_pricing_eligible = TRUE;")

        if records:
            flag_df = pd.DataFrame(records)
            con.register("_tmp_dq_flags", flag_df)
            try:
                con.execute(
                    """
                    UPDATE fact_crop_production AS f
                    SET
                        dq_flags = d.dq_flags,
                        is_pricing_eligible = d.is_pricing_eligible
                    FROM _tmp_dq_flags AS d
                    WHERE f._source_row_num = d._source_row_num;
                    """
                )
            finally:
                con.unregister("_tmp_dq_flags")

        con.execute(
            """
            CREATE OR REPLACE VIEW vw_pricing_yields AS
            SELECT
                f._source_row_num,
                f.location_id,
                l.state_name,
                l.district_name,
                f.crop_year,
                s.season_name,
                c.crop_name,
                f.area_ha,
                f.production_tonnes,
                f.yield_t_per_ha,
                f.dq_flags
            FROM fact_crop_production f
            JOIN dim_location l ON f.location_id = l.location_id
            JOIN dim_season   s ON f.season_id   = s.season_id
            JOIN dim_crop     c ON f.crop_id     = c.crop_id
            WHERE f.is_pricing_eligible = TRUE;
            """
        )
        con.execute("COMMIT;")
    except Exception:
        con.execute("ROLLBACK;")
        raise

def write_dq_report(results, counts, report_path):
    """Render dq_report.md automatically from live check results (zero manual typing)."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = [
        "# Data Quality Report",
        "",
        f"**Generated:** {generated_at}  ",
        f"**Circuit Breaker Threshold:** `> {CIRCUIT_BREAKER_PCT}%` promotes `WARN` to `BLOCK`",
        "",
        "## 1. Pipeline Row Reconciliation",
        "",
        "| Stage | Row Count | Notes |",
        "| :--- | ---: | :--- |",
        f"| Raw Ingested (`raw_crop_production`) | {counts['raw']:,} | Immutable source CSV loaded as text |",
        f"| Clean Layer (`clean_crop_production`) | {counts['clean']:,} | Exact duplicates deterministically collapsed |",
        f"| Structural Quarantine (`quarantine`) | {counts['quarantine']:,} | PK/type/negative contract violators isolated |",
        f"| Curated Fact (`fact_crop_production`) | {counts['fact']:,} | Enforced PK, FK, and CHECK constraints |",
        f"| **Pricing-Eligible View (`vw_pricing_yields`)** | **{counts['pricing_eligible']:,}** | Clean rows safe for actuarial yield modeling |",
        "",
        "## 2. Rule-as-Data Check Summary",
        "",
        "| Check ID | Dimension | Status | Action | Failed Rows | Failed % | Rule |",
        "| :--- | :--- | :---: | :---: | ---: | ---: | :--- |",
    ]

    for r in results:
        lines.append(
            f"| `{r['check_id']}` | {r['dimension']} | **{r['status']}** | "
            f"`{r['action']}` | {r['failed_count']:,} | {r['failed_pct']}% | {r['rule']} |"
        )

    lines.extend(["", "## 3. Concrete Failure Samples (Up to 5 Rows per Triggered Check)", ""])

    any_samples = False
    for r in results:
        if r["failed_count"] == 0:
            continue
        any_samples = True
        lines.append(f"### `{r['check_id']}` ({r['failed_count']:,} rows — `{r['action']}`)")
        lines.append("")

        sample_df = pd.DataFrame(r["samples"])
        headers = list(sample_df.columns)
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for _, row in sample_df.iterrows():
            vals = ["NULL" if pd.isna(v) else str(v) for v in row.values]
            lines.append("| " + " | ".join(vals) + " |")
        lines.append("")

    if not any_samples:
        lines.append("All quality checks passed with 0 offending rows.")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Wrote automated DQ report to %s", report_path)


def run_dq_checks(con, report_path=DQ_REPORT_PATH):
    """Execute all DQ checks, update fact flags, write dq_report.md, and enforce circuit breakers."""
    raw_rows = con.execute("SELECT COUNT(*) FROM raw_crop_production;").fetchone()[0]
    clean_rows = con.execute("SELECT COUNT(*) FROM clean_crop_production;").fetchone()[0]
    fact_rows = con.execute("SELECT COUNT(*) FROM fact_crop_production;").fetchone()[0]
    quarantine_rows = con.execute("SELECT COUNT(*) FROM quarantine;").fetchone()[0]

    results = []
    flags_by_row = {}
    excluded_rows = set()

    # 1. Run all declarative SQL rules
    for rule in build_sql_rules():
        res, row_nums = run_sql_rule(con, rule, clean_rows)
        results.append(res)
        if rule["targets_fact"] and row_nums:
            for rn in row_nums:
                flags_by_row.setdefault(rn, []).append(rule["check_id"])
                if rule["action"] == "EXCLUDE":
                    excluded_rows.add(rn)

    # 2. Run statistical per-crop upper-tail yield outlier check
    outlier_res, outlier_rows = run_yield_outlier_check(con, clean_rows)
    results.append(outlier_res)
    for rn in outlier_rows:
        flags_by_row.setdefault(rn, []).append(outlier_res["check_id"])
        excluded_rows.add(rn)

    # 3. Persist flags & pricing eligibility back into DuckDB
    apply_flags_and_build_view(con, flags_by_row, excluded_rows)
    pricing_eligible = con.execute("SELECT COUNT(*) FROM vw_pricing_yields;").fetchone()[0]

    counts = {
        "raw": raw_rows,
        "clean": clean_rows,
        "quarantine": quarantine_rows,
        "fact": fact_rows,
        "pricing_eligible": pricing_eligible,
    }

    # 4. Always write dq_report.md BEFORE checking circuit breakers so engineers
    # have full diagnostic evidence even if the pipeline halts.
    write_dq_report(results, counts, report_path)

    # 5. Enforce Gate 2 Adaptive Circuit Breakers
    blocked = [r for r in results if r["status"] == "BLOCK"]
    if blocked:
        names = [f"{r['check_id']} ({r['failed_pct']}%)" for r in blocked]
        raise RuntimeError(f"DQ circuit breaker tripped! Blocked checks: {names}")

    logger.info(
        "DQ checks complete | fact=%d | pricing_eligible=%d | excluded=%d",
        fact_rows,
        pricing_eligible,
        fact_rows - pricing_eligible,
    )
    return counts
