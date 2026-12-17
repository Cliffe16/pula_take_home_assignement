-- Wrap the whole build in a transaction 
BEGIN TRANSACTION;

-- Drop the fact table first because it has foreign keys pointing to the dims
DROP TABLE IF EXISTS fact_crop_production;
DROP TABLE IF EXISTS dim_location;
DROP TABLE IF EXISTS dim_crop;
DROP TABLE IF EXISTS dim_season;
DROP TABLE IF EXISTS quarantine;

-- Tag any row that breaks the database rules.
CREATE OR REPLACE TEMP TABLE _checked_rows AS
SELECT
    *,
    CONCAT_WS(
        '|',
        CASE
            WHEN state_name IS NULL
              OR district_name     IS NULL
              OR crop_year     IS NULL
              OR season        IS NULL
              OR crop          IS NULL
            THEN 'missing_required_key'
        END,
        CASE
            WHEN _year_cast_failed OR _area_cast_failed OR _prod_cast_failed
            THEN 'uncastable_numeric'
        END,
        CASE
            WHEN _is_conflicting_duplicate
            THEN 'conflicting_duplicate_key'
        END,
        CASE
            WHEN area_ha < 0 OR production_tonnes < 0
            THEN 'negative_quantity'
        END
    ) AS quarantine_reason
FROM clean_crop_production;


-- Separate rejected rows instead of deleting them
CREATE TABLE quarantine AS
SELECT
    _source_row_num,
    _source_file,
    _ingested_at,
    quarantine_reason,
    state_name,
    district_name,
    CAST(crop_year AS INTEGER) AS crop_year,
    season,
    crop,
    area_ha,
    production_tonnes,
    _raw_crop_year,
    _raw_area,
    _raw_production
FROM _checked_rows
WHERE quarantine_reason <> '';

-- Create Dimension Tables
CREATE TABLE dim_location (
    location_id   VARCHAR PRIMARY KEY,
    state_name VARCHAR NOT NULL,
    district_name     VARCHAR NOT NULL,
    UNIQUE (state_name, district_name)
);

INSERT INTO dim_location (location_id, state_name, district_name)
SELECT DISTINCT
    md5(state_name || '|' || district_name) AS location_id,
    state_name,
    district_name
FROM _checked_rows
WHERE quarantine_reason = ''
ORDER BY state_name, district_name;


CREATE TABLE dim_crop (
    crop_id   VARCHAR PRIMARY KEY,
    crop_name VARCHAR NOT NULL UNIQUE
);

INSERT INTO dim_crop (crop_id, crop_name)
SELECT DISTINCT
    md5(crop) AS crop_id,
    crop
FROM _checked_rows
WHERE quarantine_reason = ''
ORDER BY crop;


CREATE TABLE dim_season (
    season_id   VARCHAR PRIMARY KEY,
    season_name VARCHAR NOT NULL UNIQUE
);

INSERT INTO dim_season (season_id, season_name)
SELECT DISTINCT
    md5(season) AS season_id,
    season
FROM _checked_rows
WHERE quarantine_reason = ''
ORDER BY season;

-- Create Dimension Tables
CREATE TABLE fact_crop_production (
    location_id         VARCHAR NOT NULL REFERENCES dim_location(location_id),
    crop_year           INTEGER NOT NULL,
    season_id           VARCHAR NOT NULL REFERENCES dim_season(season_id),
    crop_id             VARCHAR NOT NULL REFERENCES dim_crop(crop_id),
    area_ha             DOUBLE  CHECK (area_ha >= 0),
    production_tonnes   DOUBLE  CHECK (production_tonnes >= 0),
    yield_t_per_ha      DOUBLE  CHECK (yield_t_per_ha >= 0),
    is_pricing_eligible BOOLEAN NOT NULL DEFAULT TRUE,
    dq_flags            VARCHAR NOT NULL DEFAULT '',
    _source_row_num     BIGINT  NOT NULL,

    PRIMARY KEY (location_id, crop_year, season_id, crop_id)
);

INSERT INTO fact_crop_production (
    location_id,
    crop_year,
    season_id,
    crop_id,
    area_ha,
    production_tonnes,
    yield_t_per_ha,
    _source_row_num
)
SELECT
    md5(state_name || '|' || district_name) AS location_id,
    CAST(crop_year AS INTEGER)             AS crop_year,
    md5(season)                            AS season_id,
    md5(crop)                              AS crop_id,
    area_ha,
    production_tonnes,
    yield_t_per_ha,
    _source_row_num
FROM _checked_rows
WHERE quarantine_reason = ''
ORDER BY _source_row_num;

-- Delete stagin table and commit everything together
DROP TABLE _checked_rows;

COMMIT;
