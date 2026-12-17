# Data Quality Report

**Generated:** 2026-12-17 16:57:34  
**Circuit Breaker Threshold:** `> 15.0%` promotes `WARN` to `BLOCK`

## 1. Pipeline Row Reconciliation

| Stage | Row Count | Notes |
| :--- | ---: | :--- |
| Raw Ingested (`raw_crop_production`) | 246,091 | Immutable source CSV loaded as text |
| Clean Layer (`clean_crop_production`) | 246,091 | Exact duplicates deterministically collapsed |
| Structural Quarantine (`quarantine`) | 0 | PK/type/negative contract violators isolated |
| Curated Fact (`fact_crop_production`) | 246,091 | Enforced PK, FK, and CHECK constraints |
| **Pricing-Eligible View (`vw_pricing_yields`)** | **227,059** | Clean rows safe for actuarial yield modeling |

## 2. Rule-as-Data Check Summary

| Check ID | Dimension | Status | Action | Failed Rows | Failed % | Rule |
| :--- | :--- | :---: | :---: | ---: | ---: | :--- |
| `DQ_01_EXACT_DUPLICATES` | Uniqueness | **PASS** | `FIX` | 0 | 0.0% | Exact duplicate rows collapsed deterministically after text cleaning |
| `DQ_02_CONFLICTING_DUPLICATES` | Uniqueness | **PASS** | `EXCLUDE` | 0 | 0.0% | Same (state, district, year, season, crop) with conflicting area or production |
| `DQ_03_STRUCTURAL_VIOLATIONS` | Completeness / Valid Values | **PASS** | `EXCLUDE` | 0 | 0.0% | Missing required key, uncastable numeric string, or negative quantity |
| `DQ_04_NULL_PRODUCTION` | Completeness | **WARN** | `EXCLUDE` | 3,730 | 1.516% | Production is NULL (kept as NULL, never coerced to 0; excluded from yield pricing) |
| `DQ_05_INVALID_SEASON` | Valid Values | **PASS** | `EXCLUDE` | 0 | 0.0% | Season must be in ['kharif', 'rabi', 'whole_year', 'summer', 'winter', 'autumn'] |
| `DQ_06_INVALID_YEAR` | Valid Values | **PASS** | `EXCLUDE` | 0 | 0.0% | Crop year must be between 1950 and 2026 |
| `DQ_07_ZERO_AREA_WITH_PROD` | Consistency | **PASS** | `EXCLUDE` | 0 | 0.0% | area_ha = 0 while production_tonnes > 0 (physically impossible) |
| `DQ_08_ZERO_PROD_WITH_AREA` | Consistency | **WARN** | `FLAG` | 3,523 | 1.432% | area_ha > 0 and production_tonnes = 0 (verify total crop failure vs. disguised NULL) |
| `DQ_09_UNIT_MISMATCH_CROP` | Statistical Plausibility | **WARN** | `EXCLUDE` | 9,743 | 3.959% | Non-tonne unit crops (coconut, cotton(lint), jute, mesta) excluded from tonne-based yield pricing |
| `DQ_10_UPPER_YIELD_OUTLIER` | Statistical Plausibility | **WARN** | `EXCLUDE` | 5,784 | 2.35% | Upper-tail per-crop yield spike (Modified Z > 3.5 or above agronomic ceiling) |

## 3. Concrete Failure Samples (Up to 5 Rows per Triggered Check)

### `DQ_04_NULL_PRODUCTION` (3,730 rows — `EXCLUDE`)

| _source_row_num | state_name | district_name | crop_year | season_name | crop_name | area_ha | production_tonnes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 245866 | west bengal | purulia | 2008 | rabi | khesari | 2.0 | NULL |
| 47126 | chhattisgarh | bemetara | 2014 | rabi | horse-gram | 2.0 | NULL |
| 47149 | chhattisgarh | bijapur | 2006 | kharif | arhar/tur | 11.0 | NULL |
| 47150 | chhattisgarh | bijapur | 2006 | kharif | groundnut | 12.0 | NULL |
| 47151 | chhattisgarh | bijapur | 2006 | kharif | horse-gram | 456.0 | NULL |

### `DQ_08_ZERO_PROD_WITH_AREA` (3,523 rows — `FLAG`)

| _source_row_num | state_name | district_name | crop_year | season_name | crop_name | area_ha | production_tonnes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 431 | andhra pradesh | anantapur | 2002 | whole_year | other vegetables | 1767.0 | 0.0 |
| 1214 | andhra pradesh | chittoor | 2002 | whole_year | other vegetables | 918.0 | 0.0 |
| 2008 | andhra pradesh | east godavari | 2002 | whole_year | other vegetables | 3142.0 | 0.0 |
| 2748 | andhra pradesh | guntur | 2002 | whole_year | other vegetables | 5007.0 | 0.0 |
| 3465 | andhra pradesh | kadapa | 2002 | whole_year | other vegetables | 433.0 | 0.0 |

### `DQ_09_UNIT_MISMATCH_CROP` (9,743 rows — `EXCLUDE`)

| _source_row_num | state_name | district_name | crop_year | season_name | crop_name | area_ha | production_tonnes | yield_t_per_ha |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 6 | andaman and nicobar islands | nicobars | 2000 | whole_year | coconut | 18168.0 | 65100000.0 | 3583.22 |
| 15 | andaman and nicobar islands | nicobars | 2001 | whole_year | coconut | 18190.0 | 64430000.0 | 3542.06 |
| 24 | andaman and nicobar islands | nicobars | 2002 | whole_year | coconut | 18240.0 | 67490000.0 | 3700.11 |
| 33 | andaman and nicobar islands | nicobars | 2003 | whole_year | coconut | 18284.74 | 68580000.0 | 3750.67 |
| 42 | andaman and nicobar islands | nicobars | 2004 | whole_year | coconut | 18394.7 | 52380000.0 | 2847.56 |

### `DQ_10_UPPER_YIELD_OUTLIER` (5,784 rows — `EXCLUDE`)

| _source_row_num | state_name | district_name | crop_year | season_name | crop_name | area_ha | production_tonnes | yield_t_per_ha | crop_median_yield |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 163867 | punjab | patiala | 2011 | whole_year | sugarcane | 3.0 | 264000.0 | 88000.0 | 53.24 |
| 164317 | punjab | sangrur | 2011 | whole_year | sugarcane | 2.0 | 163000.0 | 81500.0 | 53.24 |
| 163004 | punjab | ludhiana | 2011 | whole_year | sugarcane | 2.0 | 161000.0 | 80500.0 | 53.24 |
| 161949 | punjab | fatehgarh sahib | 2011 | whole_year | sugarcane | 2.0 | 151000.0 | 75500.0 | 53.24 |
| 164039 | punjab | rupnagar | 2011 | whole_year | sugarcane | 3.0 | 224000.0 | 74666.67 | 53.24 |
