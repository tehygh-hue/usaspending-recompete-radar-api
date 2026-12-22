# SAMPLE_OUTPUT — USAspending Federal Contract Recompete Radar API

- Generated: 2026-12-22T23:53:41+00:00
- API version: **1.0.0** · service: `usaspending-recompete-radar` · window as_of **2026-12-22** (2027-01-21 → 2027-06-20)
- pytest result (mock + live): `74 passed in 19.98s`

All responses below were produced live: FastAPI `TestClient` → the real public **api.usaspending.gov** API v2 (no API key). The USAspending award data is revised daily, so counts, contracts and scores will differ when you re-run.

## 1. GET /health

```json
{
  "status": "ok",
  "service": "usaspending-recompete-radar",
  "version": "1.0.0",
  "sources": [
    "usaspending_award_search",
    "usaspending_award_count",
    "usaspending_toptier_agencies"
  ]
}
```

## 2. POST /v1/recompetes — default window (30–180 days, contracts ≥ $30M)

```bash
curl -X POST "$BASE_URL/v1/recompetes" -H "Content-Type: application/json" \
  -d '{"limit": 10}'
```

Window summary: **1,974 contracts** expiring inside the window · total value **$368,000,833,321** · median award **$57,849,952** · **994 incumbents** · **26 agencies** · avg score **72.5** · by priority `{
  "ENGAGE_NOW": 419,
  "TRACK": 1106,
  "PIPELINE": 449
}`

Scan telemetry: universe **42,588** contracts (max page 426) · first window page **355** · pages probed **16** · pages fetched **24** · truncated **False** · slice cache hit **False**

Top 10 ranked leads (as returned):

| # | recompete_score | priority | award_id | incumbent | agency (sub) | award_amount | end_date | days left |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 100.0 | ENGAGE_NOW | `DEAC0584OR21400` | LOCKHEED MARTIN SERVICES, LLC | Department of Energy | $20,646,113,720 | 2027-02-28 | 68 |
| 2 | 100.0 | ENGAGE_NOW | `NNJ06TA25C` | LOCKHEED MARTIN CORP | National Aeronautics and Space Administration | $15,585,937,943 | 2027-04-15 | 114 |
| 3 | 100.0 | ENGAGE_NOW | `N0001919C0010` | LOCKHEED MARTIN CORPORATION | Defense Contract Management Agency | $4,840,845,678 | 2027-04-01 | 100 |
| 4 | 100.0 | ENGAGE_NOW | `W31P4Q19C0011` | LOCKHEED MARTIN CORPORATION | Department of the Army | $4,583,057,419 | 2027-03-31 | 99 |
| 5 | 100.0 | ENGAGE_NOW | `DAAA0998E0006` | BAE SYSTEMS ORDNANCE SYSTEMS INC. | Department of the Army | $2,311,576,548 | 2027-03-31 | 99 |
| 6 | 100.0 | ENGAGE_NOW | `HQ085120C0002` | RAYTHEON COMPANY | Defense Contract Management Agency | $2,145,864,960 | 2027-03-26 | 94 |
| 7 | 100.0 | ENGAGE_NOW | `N0002415C4301` | HUNTINGTON INGALLS INCORPORATED | Department of the Navy | $1,576,009,311 | 2027-04-01 | 100 |
| 8 | 100.0 | ENGAGE_NOW | `HQ014716C0011` | LOCKHEED MARTIN CORPORATION | Missile Defense Agency | $1,385,150,884 | 2027-03-31 | 99 |
| 9 | 100.0 | ENGAGE_NOW | `FA248616C0002` | RELIANCE TEST & TECHNOLOGY, LLC | Department of the Air Force | $1,343,030,801 | 2027-03-31 | 99 |
| 10 | 100.0 | ENGAGE_NOW | `N3220521C3009` | PATRIOT CONTRACT SERVICES, LLC | Department of the Navy | $991,894,041 | 2027-03-31 | 99 |

Full response for the top 3 leads (the API returns all `limit` leads with the same shape;
`window`, `summary`, `scan`, `scoring_model`, `data_source`, `disclaimer` are shown in full):

```json
{
  "api_version": "1.0.0",
  "service": "usaspending-recompete-radar",
  "endpoint": "recompetes",
  "request_id": "47e05f0b3db4",
  "generated_at": "2026-12-22T23:53:37Z",
  "window": {
    "as_of": "2026-12-22",
    "start_date": "2027-01-21",
    "end_date": "2027-06-20",
    "window_start_days": 30,
    "window_end_days": 180,
    "used_min_award_amount": 30000000.0,
    "used_awarding_agency": null,
    "used_naics_codes": []
  },
  "summary": {
    "contracts_in_window": 1974,
    "total_expiring_value": 368000833320.74,
    "median_award_amount": 57849951.94,
    "incumbents": 994,
    "agencies": 26,
    "by_priority": {
      "ENGAGE_NOW": 419,
      "TRACK": 1106,
      "PIPELINE": 449
    },
    "avg_recompete_score": 72.5,
    "max_recompete_score": 100.0,
    "returned": 10,
    "sort_by": "recompete_score",
    "used_min_award_amount": 30000000.0,
    "used_awarding_agency": null,
    "used_naics_codes": []
  },
  "recompetes": [
    {
      "award_id": "DEAC0584OR21400",
      "generated_internal_id": "CONT_AWD_DEAC0584OR21400_8900_-NONE-_-NONE-",
      "incumbent": "LOCKHEED MARTIN SERVICES, LLC",
      "awarding_agency": "Department of Energy",
      "awarding_sub_agency": "Department of Energy",
      "agency_slug": "department-of-energy",
      "contract_award_type": "DEFINITIVE CONTRACT",
      "naics": {
        "code": "561210",
        "description": "FACILITIES SUPPORT SERVICES"
      },
      "psc": {
        "code": "M181",
        "description": "OPER OF GOVT R&D GOCO FACILITIES"
      },
      "description": "MANAGEMENT AND OPERATION OF Y-12 PLANT AND OTHER PROGRAMS",
      "description_truncated": false,
      "award_amount": 20646113720.09,
      "start_date": "1984-04-30",
      "end_date": "2027-02-28",
      "term_days": 15644,
      "days_until_expiration": 68,
      "recompete_score": 100.0,
      "priority": "ENGAGE_NOW",
      "score_breakdown": {
        "value_points": 40.0,
        "timing_points": 30.0,
        "term_points": 15.0,
        "award_type_points": 15.0,
        "raw_total": 100.0,
        "recompete_score": 100.0,
        "inputs": {
          "award_amount": 20646113720.09,
          "days_until_expiration": 68,
          "term_days": 15644,
          "contract_award_type": "DEFINITIVE CONTRACT"
        },
        "formula": "value_points + timing_points + term_points + award_type_points"
      },
      "recommended_action": {
        "code": "ENGAGE_NOW",
        "priority": "P1",
        "timeframe_days": 14,
        "summary": "High-value contract expiring inside the recompete sweet spot. Open the capture now: identify the requiring activity's contracting office and the incumbent's re-bid position.",
        "steps": [
          "Open the award on USAspending (https://www.usaspending.gov/award/CONT_AWD_DEAC0584OR21400_8900_-NONE-_-NONE-) and confirm the scope (FACILITIES SUPPORT SERVICES).",
          "Contact the contracting office at Department of Energy for the recompete acquisition plan and market-research notice.",
          "Watch SAM.gov / FPDS for a presolicitation notice and map the incumbent's teaming partners.",
          "Run a bid/no-bid review within 14 days and assign a capture owner."
        ]
      },
      "links": {
        "usaspending": "https://www.usaspending.gov/award/CONT_AWD_DEAC0584OR21400_8900_-NONE-_-NONE-"
      },
      "rank": 1
    },
    {
      "award_id": "NNJ06TA25C",
      "generated_internal_id": "CONT_AWD_NNJ06TA25C_8000_-NONE-_-NONE-",
      "incumbent": "LOCKHEED MARTIN CORP",
      "awarding_agency": "National Aeronautics and Space Administration",
      "awarding_sub_agency": "National Aeronautics and Space Administration",
      "agency_slug": "national-aeronautics-and-space-administration",
      "contract_award_type": "DEFINITIVE CONTRACT",
      "naics": {
        "code": "541710",
        "description": "RESEARCH AND DEVELOPMENT IN THE PHYSICAL, ENGINEERING, AND LIFE SCIENCES"
      },
      "psc": {
        "code": "AR33",
        "description": "R&D- SPACE: FLIGHT (ADVANCED DEVELOPMENT)"
      },
      "description": "TAS::80 0124::TAS DESIGN, DEVELOPMENT, TEST&EVALUATION OF PROJECT ORION",
      "description_truncated": false,
      "award_amount": 15585937943.14,
      "start_date": "2006-09-06",
      "end_date": "2027-04-15",
      "term_days": 7526,
      "days_until_expiration": 114,
      "recompete_score": 100.0,
      "priority": "ENGAGE_NOW",
      "score_breakdown": {
        "value_points": 40.0,
        "timing_points": 30.0,
        "term_points": 15.0,
        "award_type_points": 15.0,
        "raw_total": 100.0,
        "recompete_score": 100.0,
        "inputs": {
          "award_amount": 15585937943.14,
          "days_until_expiration": 114,
          "term_days": 7526,
          "contract_award_type": "DEFINITIVE CONTRACT"
        },
        "formula": "value_points + timing_points + term_points + award_type_points"
      },
      "recommended_action": {
        "code": "ENGAGE_NOW",
        "priority": "P1",
        "timeframe_days": 14,
        "summary": "High-value contract expiring inside the recompete sweet spot. Open the capture now: identify the requiring activity's contracting office and the incumbent's re-bid position.",
        "steps": [
          "Open the award on USAspending (https://www.usaspending.gov/award/CONT_AWD_NNJ06TA25C_8000_-NONE-_-NONE-) and confirm the scope (RESEARCH AND DEVELOPMENT IN THE PHYSICAL, ENGINEERING, AND LIFE SCIENCES).",
          "Contact the contracting office at National Aeronautics and Space Administration for the recompete acquisition plan and market-research notice.",
          "Watch SAM.gov / FPDS for a presolicitation notice and map the incumbent's teaming partners.",
          "Run a bid/no-bid review within 14 days and assign a capture owner."
        ]
      },
      "links": {
        "usaspending": "https://www.usaspending.gov/award/CONT_AWD_NNJ06TA25C_8000_-NONE-_-NONE-"
      },
      "rank": 2
    }
  ],
  "scan": {
    "universe_total": 42588,
    "universe_cap": 50000,
    "universe_max_page": 426,
    "first_window_page": 355,
    "pages_probed": 16,
    "pages_fetched": 24,
    "pages_in_window": 21,
    "contracts_in_window": 1974,
    "truncated": false,
    "retrieved_at": "2026-12-22T23:53:33Z",
    "slice_cache_hit": false,
    "slice_cache_ttl_seconds": 3600.0
  },
  "scoring_model": {
    "version": "1.0",
    "formula": "recompete_score = value_points + timing_points + term_points + award_type_points (0-100)",
    "value_points": {
      "max": 40.0,
      "formula": "40 * clamp(log10(award_amount / 1000000) / 3, 0, 1)",
      "anchors": {
        "$1M": 0,
        "$30M": 19.7,
        "$100M": 26.7,
        "$1B": 40
      }
    },
    "timing_points": {
      "max": 30.0,
      "sweet_spot_days": [
        60,
        120
      ],
      "curve": "days<=30: 10 · 30-60: linear 10→30 · 60-120: 30 · 120-180: linear 30→12 · 180-365: linear 12→5 · >365: linear 5→0 at 730"
    },
    "term_points": {
      "max": 15.0,
      "formula": "15 * clamp(term_days / 1826, 0, 1)",
      "anchors": {
        "1 year": 3.0,
        "3 years": 9.0,
        "5+ years": 15.0
      }
    },
    "award_type_points": {
      "DEFINITIVE CONTRACT": 15.0,
      "DELIVERY ORDER": 11.0,
      "BPA CALL": 8.0,
      "PURCHASE ORDER": 5.0,
      "other": 7.0
    },
    "priority_bands": {
      "ENGAGE_NOW": "80-100",
      "TRACK": "65-79.9",
      "PIPELINE": "0-64.9"
    },
    "exposure_bands": {
      "CRITICAL": ">= $1,000,000,000",
      "HIGH": ">= $250,000,000",
      "MEDIUM": ">= $50,000,000",
      "LOW": "< $50,000,000"
    },
    "default_min_award_amount": 30000000.0
  },
  "data_source": {
    "provider": "USAspending.gov API v2 (U.S. Department of the Treasury, Bureau of the Fiscal Service)",
    "award_search_endpoint": "POST https://api.usaspending.gov/api/v2/search/spending_by_award/",
    "award_count_endpoint": "POST https://api.usaspending.gov/api/v2/search/spending_by_award_count/",
    "agencies_endpoint": "GET https://api.usaspending.gov/api/v2/references/toptier_agencies/",
    "award_type_codes": [
      "A",
      "B",
      "C",
      "D"
    ],
    "auth": "none (public keyless API)",
    "fields": "Award ID, Recipient Name, Start Date, End Date, Award Amount, Awarding Agency/Sub Agency, Description, generated_internal_id, NAICS, PSC, Contract Award Type"
  },
  "disclaimer": "Informational federal procurement intelligence from the public USAspending.gov API v2 (contracts only, award type codes A/B/C/D). Award data can lag, be revised or be incomplete; verify every lead on USAspending.gov and SAM.gov before acting. Independent tool, not affiliated with or endorsed by the U.S. Department of the Treasury or USAspending.gov."
}
```

## 3. POST /v1/agency-pipeline — expiring value by awarding sub-agency (`group_by=subtier`)

```bash
curl -X POST "$BASE_URL/v1/agency-pipeline" -H "Content-Type: application/json" \
  -d '{"group_by": "subtier", "limit": 8}'
```

Same window slice → `slice_cache_hit` **True** · groups in window **80**

| # | sub-agency | contracts | total expiring value | share | avg score | ENGAGE_NOW |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Department of Energy | 24 | $66,620,126,388 | 18.1% | 71.4 | 4 |
| 2 | Department of the Army | 326 | $44,521,432,074 | 12.1% | 72.3 | 60 |
| 3 | Department of the Navy | 362 | $41,837,718,685 | 11.4% | 71.8 | 67 |
| 4 | Department of the Air Force | 300 | $38,199,029,017 | 10.4% | 71.6 | 54 |
| 5 | Defense Contract Management Agency | 15 | $30,243,965,351 | 8.2% | 85.5 | 11 |
| 6 | Department of Veterans Affairs | 70 | $24,671,323,082 | 6.7% | 74.0 | 19 |
| 7 | National Aeronautics and Space Administration | 48 | $24,659,393,110 | 6.7% | 79.0 | 21 |
| 8 | Federal Acquisition Service | 89 | $16,274,215,732 | 4.4% | 73.2 | 21 |

```json
{
  "api_version": "1.0.0",
  "service": "usaspending-recompete-radar",
  "endpoint": "agency_pipeline",
  "request_id": "9e5cac7186c0",
  "generated_at": "2026-12-22T23:53:37Z",
  "window": {
    "as_of": "2026-12-22",
    "start_date": "2027-01-21",
    "end_date": "2027-06-20",
    "window_start_days": 30,
    "window_end_days": 180,
    "used_min_award_amount": 30000000.0,
    "used_awarding_agency": null,
    "used_naics_codes": []
  },
  "group_by": "subtier",
  "pipeline": [
    {
      "agency_name": "Department of Energy",
      "agency_slug": null,
      "expiring_contracts": 24,
      "total_expiring_value": 66620126388.33,
      "share_of_window_value": 0.181,
      "avg_recompete_score": 71.4,
      "max_recompete_score": 100.0,
      "by_priority": {
        "ENGAGE_NOW": 4,
        "TRACK": 13,
        "PIPELINE": 7
      },
      "top_contracts": [
        {
          "award_id": "DEAC0584OR21400",
          "generated_internal_id": "CONT_AWD_DEAC0584OR21400_8900_-NONE-_-NONE-",
          "incumbent": "LOCKHEED MARTIN SERVICES, LLC",
          "awarding_agency": "Department of Energy",
          "awarding_sub_agency": "Department of Energy",
          "award_amount": 20646113720.09,
          "end_date": "2027-02-28",
          "days_until_expiration": 68,
          "recompete_score": 100.0,
          "priority": "ENGAGE_NOW",
          "usaspending_url": "https://www.usaspending.gov/award/CONT_AWD_DEAC0584OR21400_8900_-NONE-_-NONE-"
        },
        {
          "award_id": "DENA0003525",
          "generated_internal_id": "CONT_AWD_DENA0003525_8900_-NONE-_-NONE-",
          "incumbent": "NATIONAL TECHNOLOGY & ENGINEERING SOLUTIONS OF SANDIA, LLC",
          "awarding_agency": "Department of Energy",
          "awarding_sub_agency": "Department of Energy",
          "award_amount": 44431535000.68,
          "end_date": "2027-04-30",
          "days_until_expiration": 129,
          "recompete_score": 97.3,
          "priority": "ENGAGE_NOW",
          "usaspending_url": "https://www.usaspending.gov/award/CONT_AWD_DENA0003525_8900_-NONE-_-NONE-"
        },
        {
          "award_id": "89233121FNA400380",
          "generated_internal_id": "CONT_AWD_89233121FNA400380_8900_GS00F0004T_4730",
          "incumbent": "PROJECT ENHANCEMENT CORPORATION",
          "awarding_agency": "Department of Energy",
          "awarding_sub_agency": "Department of Energy",
          "award_amount": 131327279.06,
          "end_date": "2027-04-30",
          "days_until_expiration": 129,
          "recompete_score": 81.5,
          "priority": "ENGAGE_NOW",
          "usaspending_url": "https://www.usaspending.gov/award/CONT_AWD_89233121FNA400380_8900_GS00F0004T_4730"
        }
      ],
      "rank": 1
    },
    {
      "agency_name": "Department of the Army",
      "agency_slug": null,
      "expiring_contracts": 326,
      "total_expiring_value": 44521432074.39,
      "share_of_window_value": 0.121,
      "avg_recompete_score": 72.3,
      "max_recompete_score": 100.0,
      "by_priority": {
        "ENGAGE_NOW": 60,
        "TRACK": 197,
        "PIPELINE": 69
      },
      "top_contracts": [
        {
          "award_id": "W31P4Q19C0011",
          "generated_internal_id": "CONT_AWD_W31P4Q19C0011_9700_-NONE-_-NONE-",
          "incumbent": "LOCKHEED MARTIN CORPORATION",
          "awarding_agency": "Department of Defense",
          "awarding_sub_agency": "Department of the Army",
          "award_amount": 4583057418.88,
          "end_date": "2027-03-31",
          "days_until_expiration": 99,
          "recompete_score": 100.0,
          "priority": "ENGAGE_NOW",
          "usaspending_url": "https://www.usaspending.gov/award/CONT_AWD_W31P4Q19C0011_9700_-NONE-_-NONE-"
        },
        {
          "award_id": "DAAA0998E0006",
          "generated_internal_id": "CONT_AWD_DAAA0998E0006_9700_-NONE-_-NONE-",
          "incumbent": "BAE SYSTEMS ORDNANCE SYSTEMS INC.",
          "awarding_agency": "Department of Defense",
          "awarding_sub_agency": "Department of the Army",
          "award_amount": 2311576548.07,
          "end_date": "2027-03-31",
          "days_until_expiration": 99,
          "recompete_score": 100.0,
          "priority": "ENGAGE_NOW",
          "usaspending_url": "https://www.usaspending.gov/award/CONT_AWD_DAAA0998E0006_9700_-NONE-_-NONE-"
        },
        {
          "award_id": "W912QR21C0027",
          "generated_internal_id": "CONT_AWD_W912QR21C0027_9700_-NONE-_-NONE-",
          "incumbent": "WALSH - TURNER JV II",
          "awarding_agency": "Department of Defense",
          "awarding_sub_agency": "Department of the Army",
          "award_amount": 973342408.0,
          "end_date": "2027-04-07",
          "days_until_expiration": 106,
          "recompete_score": 99.8,
          "priority": "ENGAGE_NOW",
          "usaspending_url": "https://www.usaspending.gov/award/CONT_AWD_W912QR21C0027_9700_-NONE-_-NONE-"
        }
      ],
      "rank": 2
    }
  ],
  "summary": {
    "groups_in_window": 80,
    "returned": 8,
    "contracts_in_window": 1974,
    "total_expiring_value": 368000833320.74,
    "top_group": {
      "agency_name": "Department of Energy",
      "total_expiring_value": 66620126388.33,
      "expiring_contracts": 24
    }
  },
  "scan": {
    "universe_total": 42588,
    "universe_cap": 50000,
    "universe_max_page": 426,
    "first_window_page": 355,
    "pages_probed": 16,
    "pages_fetched": 24,
    "pages_in_window": 21,
    "contracts_in_window": 1974,
    "truncated": false,
    "retrieved_at": "2026-12-22T23:53:33Z",
    "slice_cache_hit": true,
    "slice_cache_ttl_seconds": 3600.0
  },
  "scoring_model": {
    "version": "1.0",
    "formula": "recompete_score = value_points + timing_points + term_points + award_type_points (0-100)",
    "value_points": {
      "max": 40.0,
      "formula": "40 * clamp(log10(award_amount / 1000000) / 3, 0, 1)",
      "anchors": {
        "$1M": 0,
        "$30M": 19.7,
        "$100M": 26.7,
        "$1B": 40
      }
    },
    "timing_points": {
      "max": 30.0,
      "sweet_spot_days": [
        60,
        120
      ],
      "curve": "days<=30: 10 · 30-60: linear 10→30 · 60-120: 30 · 120-180: linear 30→12 · 180-365: linear 12→5 · >365: linear 5→0 at 730"
    },
    "term_points": {
      "max": 15.0,
      "formula": "15 * clamp(term_days / 1826, 0, 1)",
      "anchors": {
        "1 year": 3.0,
        "3 years": 9.0,
        "5+ years": 15.0
      }
    },
    "award_type_points": {
      "DEFINITIVE CONTRACT": 15.0,
      "DELIVERY ORDER": 11.0,
      "BPA CALL": 8.0,
      "PURCHASE ORDER": 5.0,
      "other": 7.0
    },
    "priority_bands": {
      "ENGAGE_NOW": "80-100",
      "TRACK": "65-79.9",
      "PIPELINE": "0-64.9"
    },
    "exposure_bands": {
      "CRITICAL": ">= $1,000,000,000",
      "HIGH": ">= $250,000,000",
      "MEDIUM": ">= $50,000,000",
      "LOW": "< $50,000,000"
    },
    "default_min_award_amount": 30000000.0
  },
  "data_source": {
    "provider": "USAspending.gov API v2 (U.S. Department of the Treasury, Bureau of the Fiscal Service)",
    "award_search_endpoint": "POST https://api.usaspending.gov/api/v2/search/spending_by_award/",
    "award_count_endpoint": "POST https://api.usaspending.gov/api/v2/search/spending_by_award_count/",
    "agencies_endpoint": "GET https://api.usaspending.gov/api/v2/references/toptier_agencies/",
    "award_type_codes": [
      "A",
      "B",
      "C",
      "D"
    ],
    "auth": "none (public keyless API)",
    "fields": "Award ID, Recipient Name, Start Date, End Date, Award Amount, Awarding Agency/Sub Agency, Description, generated_internal_id, NAICS, PSC, Contract Award Type"
  },
  "disclaimer": "Informational federal procurement intelligence from the public USAspending.gov API v2 (contracts only, award type codes A/B/C/D). Award data can lag, be revised or be incomplete; verify every lead on USAspending.gov and SAM.gov before acting. Independent tool, not affiliated with or endorsed by the U.S. Department of the Treasury or USAspending.gov."
}
```

## 4. POST /v1/incumbent-exposure — incumbents holding the most value expiring inside the window

```bash
curl -X POST "$BASE_URL/v1/incumbent-exposure" -H "Content-Type: application/json" \
  -d '{"limit": 8}'
```

Same window slice → `slice_cache_hit` **True** · incumbents in window **994** · total exposure value **$368,000,833,321**

| # | incumbent | contracts | exposure value | band | max score | top agency |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | NATIONAL TECHNOLOGY & ENGINEERING SOLUTIONS OF SANDIA, LLC | 1 | $44,431,535,001 | CRITICAL | 97.3 | Department of Energy |
| 2 | THE BOEING COMPANY | 41 | $26,639,281,271 | CRITICAL | 97.3 | Department of Defense |
| 3 | LOCKHEED MARTIN SERVICES, LLC | 2 | $20,709,768,956 | CRITICAL | 100.0 | Department of Energy |
| 4 | LOCKHEED MARTIN CORP | 11 | $19,365,032,629 | CRITICAL | 100.0 | National Aeronautics and Space Administration |
| 5 | LOCKHEED MARTIN CORPORATION | 51 | $17,035,876,022 | CRITICAL | 100.0 | Department of Defense |
| 6 | TRIWEST HEALTHCARE ALLIANCE CORP | 8 | $16,327,723,740 | CRITICAL | 96.0 | Department of Veterans Affairs |
| 7 | RAYTHEON COMPANY | 44 | $10,253,845,331 | CRITICAL | 100.0 | Department of Defense |
| 8 | BOOZ ALLEN HAMILTON INC | 46 | $5,665,527,599 | CRITICAL | 87.9 | General Services Administration |

```json
{
  "api_version": "1.0.0",
  "service": "usaspending-recompete-radar",
  "endpoint": "incumbent_exposure",
  "request_id": "be5a6a2421a7",
  "generated_at": "2026-12-22T23:53:37Z",
  "window": {
    "as_of": "2026-12-22",
    "start_date": "2027-01-21",
    "end_date": "2027-06-20",
    "window_start_days": 30,
    "window_end_days": 180,
    "used_min_award_amount": 30000000.0,
    "used_awarding_agency": null,
    "used_naics_codes": []
  },
  "incumbents": [
    {
      "incumbent": "NATIONAL TECHNOLOGY & ENGINEERING SOLUTIONS OF SANDIA, LLC",
      "expiring_contracts": 1,
      "exposure_value": 44431535000.68,
      "share_of_window_value": 0.1207,
      "exposure_band": "CRITICAL",
      "avg_recompete_score": 97.3,
      "max_recompete_score": 97.3,
      "by_priority": {
        "ENGAGE_NOW": 1,
        "TRACK": 0,
        "PIPELINE": 0
      },
      "top_agencies": [
        {
          "agency_name": "Department of Energy",
          "exposure_value": 44431535000.68
        }
      ],
      "top_contracts": [
        {
          "award_id": "DENA0003525",
          "generated_internal_id": "CONT_AWD_DENA0003525_8900_-NONE-_-NONE-",
          "incumbent": "NATIONAL TECHNOLOGY & ENGINEERING SOLUTIONS OF SANDIA, LLC",
          "awarding_agency": "Department of Energy",
          "awarding_sub_agency": "Department of Energy",
          "award_amount": 44431535000.68,
          "end_date": "2027-04-30",
          "days_until_expiration": 129,
          "recompete_score": 97.3,
          "priority": "ENGAGE_NOW",
          "usaspending_url": "https://www.usaspending.gov/award/CONT_AWD_DENA0003525_8900_-NONE-_-NONE-"
        }
      ],
      "rank": 1
    },
    {
      "incumbent": "THE BOEING COMPANY",
      "expiring_contracts": 41,
      "exposure_value": 26639281271.36,
      "share_of_window_value": 0.0724,
      "exposure_band": "CRITICAL",
      "avg_recompete_score": 75.3,
      "max_recompete_score": 97.3,
      "by_priority": {
        "ENGAGE_NOW": 18,
        "TRACK": 16,
        "PIPELINE": 7
      },
      "top_agencies": [
        {
          "agency_name": "Department of Defense",
          "exposure_value": 26278673380.36
        },
        {
          "agency_name": "National Aeronautics and Space Administration",
          "exposure_value": 360607891.0
        }
      ],
      "top_contracts": [
        {
          "award_id": "N0001914C0067",
          "generated_internal_id": "CONT_AWD_N0001914C0067_9700_-NONE-_-NONE-",
          "incumbent": "THE BOEING COMPANY",
          "awarding_agency": "Department of Defense",
          "awarding_sub_agency": "Defense Contract Management Agency",
          "award_amount": 18111511069.78,
          "end_date": "2027-04-30",
          "days_until_expiration": 129,
          "recompete_score": 97.3,
          "priority": "ENGAGE_NOW",
          "usaspending_url": "https://www.usaspending.gov/award/CONT_AWD_N0001914C0067_9700_-NONE-_-NONE-"
        },
        {
          "award_id": "H9224120F0020",
          "generated_internal_id": "CONT_AWD_H9224120F0020_9700_W9121516G0001_9700",
          "incumbent": "THE BOEING COMPANY",
          "awarding_agency": "Department of Defense",
          "awarding_sub_agency": "Defense Contract Management Agency",
          "award_amount": 517170127.0,
          "end_date": "2027-03-11",
          "days_until_expiration": 79,
          "recompete_score": 92.2,
          "priority": "ENGAGE_NOW",
          "usaspending_url": "https://www.usaspending.gov/award/CONT_AWD_H9224120F0020_9700_W9121516G0001_9700"
        },
        {
          "award_id": "N0001916C0006",
          "generated_internal_id": "CONT_AWD_N0001916C0006_9700_-NONE-_-NONE-",
          "incumbent": "THE BOEING COMPANY",
          "awarding_agency": "Department of Defense",
          "awarding_sub_agency": "Department of the Navy",
          "award_amount": 220964165.91,
          "end_date": "2027-03-07",
          "days_until_expiration": 75,
          "recompete_score": 91.3,
          "priority": "ENGAGE_NOW",
          "usaspending_url": "https://www.usaspending.gov/award/CONT_AWD_N0001916C0006_9700_-NONE-_-NONE-"
        }
      ],
      "rank": 2
    }
  ],
  "summary": {
    "incumbents_in_window": 994,
    "returned": 8,
    "contracts_in_window": 1974,
    "total_exposure_value": 368000833320.74,
    "top_incumbent": {
      "incumbent": "NATIONAL TECHNOLOGY & ENGINEERING SOLUTIONS OF SANDIA, LLC",
      "exposure_value": 44431535000.68,
      "expiring_contracts": 1,
      "exposure_band": "CRITICAL"
    }
  },
  "scan": {
    "universe_total": 42588,
    "universe_cap": 50000,
    "universe_max_page": 426,
    "first_window_page": 355,
    "pages_probed": 16,
    "pages_fetched": 24,
    "pages_in_window": 21,
    "contracts_in_window": 1974,
    "truncated": false,
    "retrieved_at": "2026-12-22T23:53:33Z",
    "slice_cache_hit": true,
    "slice_cache_ttl_seconds": 3600.0
  },
  "scoring_model": {
    "version": "1.0",
    "formula": "recompete_score = value_points + timing_points + term_points + award_type_points (0-100)",
    "value_points": {
      "max": 40.0,
      "formula": "40 * clamp(log10(award_amount / 1000000) / 3, 0, 1)",
      "anchors": {
        "$1M": 0,
        "$30M": 19.7,
        "$100M": 26.7,
        "$1B": 40
      }
    },
    "timing_points": {
      "max": 30.0,
      "sweet_spot_days": [
        60,
        120
      ],
      "curve": "days<=30: 10 · 30-60: linear 10→30 · 60-120: 30 · 120-180: linear 30→12 · 180-365: linear 12→5 · >365: linear 5→0 at 730"
    },
    "term_points": {
      "max": 15.0,
      "formula": "15 * clamp(term_days / 1826, 0, 1)",
      "anchors": {
        "1 year": 3.0,
        "3 years": 9.0,
        "5+ years": 15.0
      }
    },
    "award_type_points": {
      "DEFINITIVE CONTRACT": 15.0,
      "DELIVERY ORDER": 11.0,
      "BPA CALL": 8.0,
      "PURCHASE ORDER": 5.0,
      "other": 7.0
    },
    "priority_bands": {
      "ENGAGE_NOW": "80-100",
      "TRACK": "65-79.9",
      "PIPELINE": "0-64.9"
    },
    "exposure_bands": {
      "CRITICAL": ">= $1,000,000,000",
      "HIGH": ">= $250,000,000",
      "MEDIUM": ">= $50,000,000",
      "LOW": "< $50,000,000"
    },
    "default_min_award_amount": 30000000.0
  },
  "data_source": {
    "provider": "USAspending.gov API v2 (U.S. Department of the Treasury, Bureau of the Fiscal Service)",
    "award_search_endpoint": "POST https://api.usaspending.gov/api/v2/search/spending_by_award/",
    "award_count_endpoint": "POST https://api.usaspending.gov/api/v2/search/spending_by_award_count/",
    "agencies_endpoint": "GET https://api.usaspending.gov/api/v2/references/toptier_agencies/",
    "award_type_codes": [
      "A",
      "B",
      "C",
      "D"
    ],
    "auth": "none (public keyless API)",
    "fields": "Award ID, Recipient Name, Start Date, End Date, Award Amount, Awarding Agency/Sub Agency, Description, generated_internal_id, NAICS, PSC, Contract Award Type"
  },
  "disclaimer": "Informational federal procurement intelligence from the public USAspending.gov API v2 (contracts only, award type codes A/B/C/D). Award data can lag, be revised or be incomplete; verify every lead on USAspending.gov and SAM.gov before acting. Independent tool, not affiliated with or endorsed by the U.S. Department of the Treasury or USAspending.gov."
}
```

## 5. POST /v1/recompetes — filtered: `awarding_agency=Department of Defense`, `naics_codes=[541512]`

```bash
curl -X POST "$BASE_URL/v1/recompetes" -H "Content-Type: application/json" \
  -d '{"awarding_agency": "Department of Defense", "naics_codes": ["541512"], "limit": 3}'
```

Universe **642** contracts (agency + NAICS filter applied upstream) → **63** in window · total value $5,962,737,373 · avg score **69.6** · by priority `{
  "ENGAGE_NOW": 6,
  "TRACK": 38,
  "PIPELINE": 19
}`

```json
{
  "api_version": "1.0.0",
  "service": "usaspending-recompete-radar",
  "endpoint": "recompetes",
  "request_id": "efb61b01e755",
  "generated_at": "2026-12-22T23:53:41Z",
  "window": {
    "as_of": "2026-12-22",
    "start_date": "2027-01-21",
    "end_date": "2027-06-20",
    "window_start_days": 30,
    "window_end_days": 180,
    "used_min_award_amount": 30000000.0,
    "used_awarding_agency": "Department of Defense",
    "used_naics_codes": [
      "541512"
    ]
  },
  "summary": {
    "contracts_in_window": 63,
    "total_expiring_value": 5962737372.54,
    "median_award_amount": 49464029.91,
    "incumbents": 40,
    "agencies": 1,
    "by_priority": {
      "ENGAGE_NOW": 6,
      "TRACK": 38,
      "PIPELINE": 19
    },
    "avg_recompete_score": 69.6,
    "max_recompete_score": 97.0,
    "returned": 3,
    "sort_by": "recompete_score",
    "used_min_award_amount": 30000000.0,
    "used_awarding_agency": "Department of Defense",
    "used_naics_codes": [
      "541512"
    ]
  },
  "recompetes": [
    {
      "award_id": "W52P1J20C0005",
      "generated_internal_id": "CONT_AWD_W52P1J20C0005_9700_-NONE-_-NONE-",
      "incumbent": "ACCENTURE FEDERAL SERVICES LLC",
      "awarding_agency": "Department of Defense",
      "awarding_sub_agency": "Department of the Army",
      "agency_slug": "department-of-defense",
      "contract_award_type": "DEFINITIVE CONTRACT",
      "naics": {
        "code": "541512",
        "description": "COMPUTER SYSTEMS DESIGN SERVICES"
      },
      "psc": {
        "code": "D399",
        "description": "IT AND TELECOM- OTHER IT AND TELECOMMUNICATIONS"
      },
      "description": "AWARD FOR UNIFIED ENTERPRISE RESOURCE PLANNING CAPABILITY SUPPORT SERVICES",
      "description_truncated": false,
      "award_amount": 941479179.98,
      "start_date": "2019-12-10",
      "end_date": "2027-04-30",
      "term_days": 2698,
      "days_until_expiration": 129,
      "recompete_score": 97.0,
      "priority": "ENGAGE_NOW",
      "score_breakdown": {
        "value_points": 39.7,
        "timing_points": 27.3,
        "term_points": 15.0,
        "award_type_points": 15.0,
        "raw_total": 97.0,
        "recompete_score": 97.0,
        "inputs": {
          "award_amount": 941479179.98,
          "days_until_expiration": 129,
          "term_days": 2698,
          "contract_award_type": "DEFINITIVE CONTRACT"
        },
        "formula": "value_points + timing_points + term_points + award_type_points"
      },
      "recommended_action": {
        "code": "ENGAGE_NOW",
        "priority": "P1",
        "timeframe_days": 14,
        "summary": "High-value contract expiring inside the recompete sweet spot. Open the capture now: identify the requiring activity's contracting office and the incumbent's re-bid position.",
        "steps": [
          "Open the award on USAspending (https://www.usaspending.gov/award/CONT_AWD_W52P1J20C0005_9700_-NONE-_-NONE-) and confirm the scope (COMPUTER SYSTEMS DESIGN SERVICES).",
          "Contact the contracting office at Department of the Army for the recompete acquisition plan and market-research notice.",
          "Watch SAM.gov / FPDS for a presolicitation notice and map the incumbent's teaming partners.",
          "Run a bid/no-bid review within 14 days and assign a capture owner."
        ]
      },
      "links": {
        "usaspending": "https://www.usaspending.gov/award/CONT_AWD_W52P1J20C0005_9700_-NONE-_-NONE-"
      },
      "rank": 1
    },
    {
      "award_id": "HC108422F0258",
      "generated_internal_id": "CONT_AWD_HC108422F0258_9700_47QTCK18D0047_4732",
      "incumbent": "ECS FEDERAL, LLC",
      "awarding_agency": "Department of Defense",
      "awarding_sub_agency": "Defense Information Systems Agency",
      "agency_slug": "department-of-defense",
      "contract_award_type": "DELIVERY ORDER",
      "naics": {
        "code": "541512",
        "description": "COMPUTER SYSTEMS DESIGN SERVICES"
      },
      "psc": {
        "code": "DJ01",
        "description": "IT AND TELECOM - SECURITY AND COMPLIANCE SUPPORT SERVICES (LABOR)"
      },
      "description": "AESS 2.0 - ENDPOINT PROTECTION",
      "description_truncated": false,
      "award_amount": 294609483.12,
      "start_date": "2022-09-29",
      "end_date": "2027-03-28",
      "term_days": 1641,
      "days_until_expiration": 96,
      "recompete_score": 87.4,
      "priority": "ENGAGE_NOW",
      "score_breakdown": {
        "value_points": 32.9,
        "timing_points": 30.0,
        "term_points": 13.5,
        "award_type_points": 11.0,
        "raw_total": 87.4,
        "recompete_score": 87.4,
        "inputs": {
          "award_amount": 294609483.12,
          "days_until_expiration": 96,
          "term_days": 1641,
          "contract_award_type": "DELIVERY ORDER"
        },
        "formula": "value_points + timing_points + term_points + award_type_points"
      },
      "recommended_action": {
        "code": "ENGAGE_NOW",
        "priority": "P1",
        "timeframe_days": 14,
        "summary": "High-value contract expiring inside the recompete sweet spot. Open the capture now: identify the requiring activity's contracting office and the incumbent's re-bid position.",
        "steps": [
          "Open the award on USAspending (https://www.usaspending.gov/award/CONT_AWD_HC108422F0258_9700_47QTCK18D0047_4732) and confirm the scope (COMPUTER SYSTEMS DESIGN SERVICES).",
          "Contact the contracting office at Defense Information Systems Agency for the recompete acquisition plan and market-research notice.",
          "Watch SAM.gov / FPDS for a presolicitation notice and map the incumbent's teaming partners.",
          "Run a bid/no-bid review within 14 days and assign a capture owner."
        ]
      },
      "links": {
        "usaspending": "https://www.usaspending.gov/award/CONT_AWD_HC108422F0258_9700_47QTCK18D0047_4732"
      },
      "rank": 2
    },
    {
      "award_id": "FA872323F9010",
      "generated_internal_id": "CONT_AWD_FA872323F9010_9700_47QTCK18D0001_4732",
      "incumbent": "SCIENCE APPLICATIONS INTERNATIONAL CORPORATION",
      "awarding_agency": "Department of Defense",
      "awarding_sub_agency": "Department of the Air Force",
      "agency_slug": "department-of-defense",
      "contract_award_type": "DELIVERY ORDER",
      "naics": {
        "code": "541512",
        "description": "COMPUTER SYSTEMS DESIGN SERVICES"
      },
      "psc": {
        "code": "M1BC",
        "description": "OPERATION OF RADAR AND NAVIGATIONAL FACILITIES"
      },
      "description": "GMASS",
      "description_truncated": false,
      "award_amount": 285475608.42,
      "start_date": "2023-09-25",
      "end_date": "2027-03-24",
      "term_days": 1276,
      "days_until_expiration": 92,
      "recompete_score": 84.2,
      "priority": "ENGAGE_NOW",
      "score_breakdown": {
        "value_points": 32.7,
        "timing_points": 30.0,
        "term_points": 10.5,
        "award_type_points": 11.0,
        "raw_total": 84.2,
        "recompete_score": 84.2,
        "inputs": {
          "award_amount": 285475608.42,
          "days_until_expiration": 92,
          "term_days": 1276,
          "contract_award_type": "DELIVERY ORDER"
        },
        "formula": "value_points + timing_points + term_points + award_type_points"
      },
      "recommended_action": {
        "code": "ENGAGE_NOW",
        "priority": "P1",
        "timeframe_days": 14,
        "summary": "High-value contract expiring inside the recompete sweet spot. Open the capture now: identify the requiring activity's contracting office and the incumbent's re-bid position.",
        "steps": [
          "Open the award on USAspending (https://www.usaspending.gov/award/CONT_AWD_FA872323F9010_9700_47QTCK18D0001_4732) and confirm the scope (COMPUTER SYSTEMS DESIGN SERVICES).",
          "Contact the contracting office at Department of the Air Force for the recompete acquisition plan and market-research notice.",
          "Watch SAM.gov / FPDS for a presolicitation notice and map the incumbent's teaming partners.",
          "Run a bid/no-bid review within 14 days and assign a capture owner."
        ]
      },
      "links": {
        "usaspending": "https://www.usaspending.gov/award/CONT_AWD_FA872323F9010_9700_47QTCK18D0001_4732"
      },
      "rank": 3
    }
  ],
  "scan": {
    "universe_total": 642,
    "universe_cap": 50000,
    "universe_max_page": 7,
    "first_window_page": 6,
    "pages_probed": 5,
    "pages_fetched": 2,
    "pages_in_window": 2,
    "contracts_in_window": 63,
    "truncated": false,
    "retrieved_at": "2026-12-22T23:53:38Z",
    "slice_cache_hit": false,
    "slice_cache_ttl_seconds": 3600.0
  },
  "scoring_model": {
    "version": "1.0",
    "formula": "recompete_score = value_points + timing_points + term_points + award_type_points (0-100)",
    "value_points": {
      "max": 40.0,
      "formula": "40 * clamp(log10(award_amount / 1000000) / 3, 0, 1)",
      "anchors": {
        "$1M": 0,
        "$30M": 19.7,
        "$100M": 26.7,
        "$1B": 40
      }
    },
    "timing_points": {
      "max": 30.0,
      "sweet_spot_days": [
        60,
        120
      ],
      "curve": "days<=30: 10 · 30-60: linear 10→30 · 60-120: 30 · 120-180: linear 30→12 · 180-365: linear 12→5 · >365: linear 5→0 at 730"
    },
    "term_points": {
      "max": 15.0,
      "formula": "15 * clamp(term_days / 1826, 0, 1)",
      "anchors": {
        "1 year": 3.0,
        "3 years": 9.0,
        "5+ years": 15.0
      }
    },
    "award_type_points": {
      "DEFINITIVE CONTRACT": 15.0,
      "DELIVERY ORDER": 11.0,
      "BPA CALL": 8.0,
      "PURCHASE ORDER": 5.0,
      "other": 7.0
    },
    "priority_bands": {
      "ENGAGE_NOW": "80-100",
      "TRACK": "65-79.9",
      "PIPELINE": "0-64.9"
    },
    "exposure_bands": {
      "CRITICAL": ">= $1,000,000,000",
      "HIGH": ">= $250,000,000",
      "MEDIUM": ">= $50,000,000",
      "LOW": "< $50,000,000"
    },
    "default_min_award_amount": 30000000.0
  },
  "data_source": {
    "provider": "USAspending.gov API v2 (U.S. Department of the Treasury, Bureau of the Fiscal Service)",
    "award_search_endpoint": "POST https://api.usaspending.gov/api/v2/search/spending_by_award/",
    "award_count_endpoint": "POST https://api.usaspending.gov/api/v2/search/spending_by_award_count/",
    "agencies_endpoint": "GET https://api.usaspending.gov/api/v2/references/toptier_agencies/",
    "award_type_codes": [
      "A",
      "B",
      "C",
      "D"
    ],
    "auth": "none (public keyless API)",
    "fields": "Award ID, Recipient Name, Start Date, End Date, Award Amount, Awarding Agency/Sub Agency, Description, generated_internal_id, NAICS, PSC, Contract Award Type"
  },
  "disclaimer": "Informational federal procurement intelligence from the public USAspending.gov API v2 (contracts only, award type codes A/B/C/D). Award data can lag, be revised or be incomplete; verify every lead on USAspending.gov and SAM.gov before acting. Independent tool, not affiliated with or endorsed by the U.S. Department of the Treasury or USAspending.gov."
}
```

## 6. Error responses

`POST /v1/recompetes` with an unknown agency → HTTP 422 (with a did-you-mean hint):

```json
{
  "detail": "Unknown awarding_agency 'Department of Defnse'. Use a USAspending toptier agency name (e.g. 'Department of Defense'), its abbreviation (e.g. 'DOD') or its slug. Did you mean: Department of Defense, Department of Energy, Department of Justice?"
}
```

`POST /v1/recompetes` with `min_award_amount: 1000000` (universe above the 50,000-result cap) → HTTP 422:

```json
{
  "detail": "The USAspending filter universe has 794,141 contracts with min_award_amount=$1,000,000, above the 50,000-result pagination cap of the award search API. Raise min_award_amount (the default $30,000,000 yields about 42,600 contracts) or narrow the query with awarding_agency / naics_codes."
}
```

`POST /v1/recompetes` with `window_end_days <= window_start_days` → HTTP 422:

```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": [
        "body"
      ],
      "msg": "Value error, window_end_days must be greater than window_start_days.",
      "input": {
        "window_start_days": 60,
        "window_end_days": 30
      },
      "ctx": {
        "error": {}
      }
    }
  ]
}
```

Validation failures return HTTP **422** (`detail` string or Pydantic error list); when `RAPIDAPI_PROXY_SECRET` is configured, a missing/invalid `X-RapidAPI-Proxy-Secret` returns **401**; if the USAspending API fails (5xx / network / persistent 403), the API returns **503**.

## 7. Scoring model (v1.0) — also returned as `scoring_model` in every response

```
recompete_score = value_points + timing_points + term_points + award_type_points   (0–100)

value_points       0–40   40 * clamp(log10(award_amount / 1,000,000) / 3, 0, 1)   ($1M→0, $30M→19.7, $100M→26.7, $1B→40)
timing_points      0–30   days<=30:10 · 30–60: linear 10→30 · 60–120: 30 (sweet spot) · 120–180: linear 30→12 ·
                          180–365: linear 12→5 · 365–730: linear 5→0
term_points        0–15   15 * clamp(term_days / 1826, 0, 1)                       (1y→3.0, 3y→9.0, 5y+→15)
award_type_points  0–15   DEFINITIVE CONTRACT 15 · DELIVERY ORDER 11 · BPA CALL 8 · PURCHASE ORDER 5 · other 7

priority:  ENGAGE_NOW >= 80   ·   TRACK 65–79.9   ·   PIPELINE < 65
exposure_band (incumbent-exposure):  CRITICAL >= $1B · HIGH >= $250M · MEDIUM >= $50M · LOW < $50M
```

## 8. Reproduce

```bash
cd monetization_2500/rapidapi-05-usaspending-recompete
python3 -m pytest -q                  # mocked + live smoke
python3 -m pytest -q -m 'not live'    # mocked only (offline)
uvicorn app.main:app --reload --port 8000
curl -s http://127.0.0.1:8000/health
curl -s -X POST http://127.0.0.1:8000/v1/recompetes \
  -H 'Content-Type: application/json' -d '{"limit": 10}'
python3 scripts/build_docs.py         # regenerate docs/openapi.json + docs/SAMPLE_OUTPUT.md
```
