# RapidAPI Listing — USAspending Federal Contract Recompete Radar API

Copy-paste copy for the RapidAPI Hub listing form. Everything below is English (buyer-facing).

## Listing fields

| Field | Value |
| --- | --- |
| **API Name** | USAspending Federal Contract Recompete Radar API |
| **Title (≤ 50 chars)** | USAspending Federal Contract Recompete Radar API |
| **One-line summary** | Find US federal contracts expiring in 30–180 days — recompete_score 0–100, incumbent, agency, next action |
| **Category** | Business → Sales Intelligence (secondary: Data, Government) |
| **Tags / keywords** | usaspending, federal contracts, govcon, recompete, government contracting, procurement, incumbent, naics, psc, bid intelligence, sales leads, mcp |
| **Base URL** | `https://usaspending-recompete-radar-api.onrender.com` (replace with your Render URL) |
| **OpenAPI import** | Upload `docs/openapi.json` (RapidAPI → Add API → Import OpenAPI) |
| **Auth** | API Key (RapidAPI managed: `X-RapidAPI-Key` + `X-RapidAPI-Host`) |
| **Proxy secret** | Optional `X-RapidAPI-Proxy-Secret` (set `RAPIDAPI_PROXY_SECRET` on the server and the same value in RapidAPI's Secret Headers) |
| **Health check** | `GET /health` → `{"status":"ok"}` |

## Short description (≤ 160 chars)

Find US federal contracts expiring in 30–180 days from USAspending. recompete_score 0–100, incumbent, agency, next action.

## Long description (Markdown for the listing page)

**Know which US federal contracts are up for recompete — and who holds them today — before your competitors do.**

USAspending Federal Contract Recompete Radar API reads the official, keyless **USAspending.gov API v2** award
search (contracts only: award type codes A/B/C/D) and returns the contracts whose current period of performance
ends inside a recompete window — by default **30–180 days from today**.

- **`POST /v1/recompetes`** — ranked recompete leads for the window:
  - **`recompete_score` (0–100)** with an auditable `score_breakdown` (value 0–40 · timing 0–30 · term 0–15 · award type 0–15)
  - **`priority`** + **`recommended_action`** — `ENGAGE_NOW` (≥ 80) → `TRACK` (65–79.9) → `PIPELINE` (< 65), each with `priority` (P1/P2/P3), `timeframe_days`, summary and concrete `steps[]`
  - **`days_until_expiration`**, **`end_date`**, **`award_amount`**, **`contract_award_type`**
  - **`incumbent`** (current recipient), **`awarding_agency`**, **`awarding_sub_agency`**, **`naics`**, **`psc`**, `description`
  - **`links.usaspending`** — deep link to the award on USAspending.gov
  - **`summary`** — contracts in window, total expiring value, median award, incumbents, agencies, priority counts, avg/max score
  - Filters: `awarding_agency` (name / abbreviation / slug), `naics_codes` (up to 10), `min_award_amount`; sort by `recompete_score` | `days_until_expiration` | `award_amount`
- **`POST /v1/agency-pipeline`** — expiring value grouped by awarding agency (`group_by: toptier`) or sub-agency (`subtier`): expiring contracts, total expiring value, share of window value, avg/max score, priority counts, top 3 contracts per group.
- **`POST /v1/incumbent-exposure`** — incumbents ranked by the contract value they hold that expires inside the window: exposure_value, exposure_band (`CRITICAL` ≥ $1B · `HIGH` ≥ $250M · `MEDIUM` ≥ $50M · `LOW`), priority counts, top agencies and top 3 contracts.

### Requests

| Endpoint | operationId | Body (key fields) |
| --- | --- | --- |
| `GET /health` | `health_check` | — |
| `POST /v1/recompetes` | `recompete_radar` | `window_start_days` (30), `window_end_days` (180), `min_award_amount` (30,000,000), `awarding_agency`, `naics_codes[]`, `limit` (25, ≤100), `sort_by`, `include_breakdown` (true) |
| `POST /v1/agency-pipeline` | `agency_recompete_pipeline` | window/filter fields + `group_by` (`toptier` \| `subtier`), `limit` (15), `include_top_contracts` (true) |
| `POST /v1/incumbent-exposure` | `incumbent_recompete_exposure` | window/filter fields + `limit` (15), `min_exposure_amount`, `recipient_contains`, `include_top_contracts` (true) |

### Scoring model (v1.0, auditable)

```
recompete_score = value_points + timing_points + term_points + award_type_points   (0–100)

value_points       0–40   40 * clamp(log10(award_amount / 1,000,000) / 3, 0, 1)   ($1M→0, $30M→19.7, $100M→26.7, $1B→40)
timing_points      0–30   days<=30:10 · 30–60: linear 10→30 · 60–120: 30 (sweet spot) ·
                          120–180: linear 30→12 · 180–365: linear 12→5 · 365–730: linear 5→0
term_points        0–15   15 * clamp(term_days / 1826, 0, 1)                       (1y→3.0, 3y→9.0, 5y+→15)
award_type_points  0–15   DEFINITIVE CONTRACT 15 · DELIVERY ORDER 11 · BPA CALL 8 · PURCHASE ORDER 5 · other 7

priority:  ENGAGE_NOW >= 80   ·   TRACK 65–79.9   ·   PIPELINE < 65
exposure_band (incumbent-exposure):  CRITICAL >= $1B · HIGH >= $250M · MEDIUM >= $50M · LOW < $50M
```

- Every contract carries `score_breakdown` (components + inputs + formula), so clients can re-weight the model.
- `term_days = End Date − Start Date` (USAspending period of performance); `days_until_expiration = End Date − today (UTC)`.

### How the window scan works

USAspending's award search cannot filter by period-of-performance end date — it can only **sort** by `End Date`.
The radar sizes a filter universe with the award-count endpoint (contracts with `award_amount >= min_award_amount`,
default **$30,000,000** → ~42,600 contracts), parallel-probes the pages sorted by `End Date` ascending to find the
window start, then fetches pages until the window ends. Because the USAspending page-based pagination cap is
**50,000 results**, a filter universe above that cap is rejected with HTTP 422 — raise `min_award_amount` or narrow
with `awarding_agency` / `naics_codes`. The fetched slice is cached in-process (default 1 h) and shared by all
three endpoints: the first call on a new window scans USAspending (tens of seconds), repeats are instant
(`scan.slice_cache_hit: true`).

### What it can and cannot do (be honest with buyers)

- **Coverage floor:** the default universe is federal contracts of **$30M+** (about 42,600 contracts) — the
  largest, most contested recompetes. Lower `min_award_amount` only together with `awarding_agency` /
  `naics_codes` filters that keep the universe under the 50,000-result cap.
- **Data lag / revisions:** USAspending award data is revised; `End Date` is the period-of-performance current
  end date and moves when options are exercised. `Award Amount` is the USAspending "Award Amount". An Award ID
  can repeat across different IDV orders — the unique key is `generated_internal_id`.
- **Informational only** — not a guarantee of a recompete or of eligibility. Verify every lead on USAspending.gov
  and SAM.gov.
- Independent tool. Not affiliated with or endorsed by the U.S. Department of the Treasury or USAspending.gov.

## Endpoints

| Method | Path | operationId | Description |
| --- | --- | --- | --- |
| GET | `/health` | `health_check` | Liveness probe |
| POST | `/v1/recompetes` | `recompete_radar` | Ranked recompete leads expiring inside the window |
| POST | `/v1/agency-pipeline` | `agency_recompete_pipeline` | Expiring value by awarding agency / sub-agency |
| POST | `/v1/incumbent-exposure` | `incumbent_recompete_exposure` | Incumbents ranked by expiring (exposure) value |

## Pricing plans (RapidAPI)

| Plan | Price | Quota | Notes |
| --- | --- | --- | --- |
| **Free** | $0 / mo | 20 requests / month | Evaluation, one window slice |
| **Pro** | $19 / mo | 1,000 requests / month | Capture teams / SDR pipelines |
| **Ultra** | $49 / mo | 5,000 requests / month | Bid-intelligence products, agents |

Suggested RapidAPI settings: hard quota per plan (no pay-per-request overage), Free plan rate limit 1 req/s,
Pro/Ultra 5 req/s.

## Example requests

### 1) Default 30–180 day recompete radar

```bash
curl -X POST "https://usaspending-recompete-radar-api.onrender.com/v1/recompetes" \
  -H "Content-Type: application/json" \
  -H "X-RapidAPI-Key: $RAPIDAPI_KEY" \
  -H "X-RapidAPI-Host: usaspending-recompete-radar.p.rapidapi.com" \
  -d '{"limit": 10}'
```

### 2) Filter: Department of Defense, NAICS 541512

```bash
curl -X POST "https://usaspending-recompete-radar-api.onrender.com/v1/recompetes" \
  -H "Content-Type: application/json" \
  -H "X-RapidAPI-Key: $RAPIDAPI_KEY" \
  -H "X-RapidAPI-Host: usaspending-recompete-radar.p.rapidapi.com" \
  -d '{"awarding_agency": "Department of Defense", "naics_codes": ["541512"], "limit": 10}'
```

### 3) Agency pipeline (sub-agency)

```bash
curl -X POST "https://usaspending-recompete-radar-api.onrender.com/v1/agency-pipeline" \
  -H "Content-Type: application/json" \
  -H "X-RapidAPI-Key: $RAPIDAPI_KEY" \
  -H "X-RapidAPI-Host: usaspending-recompete-radar.p.rapidapi.com" \
  -d '{"group_by": "subtier", "limit": 10}'
```

### 4) Incumbent exposure

```bash
curl -X POST "https://usaspending-recompete-radar-api.onrender.com/v1/incumbent-exposure" \
  -H "Content-Type: application/json" \
  -H "X-RapidAPI-Key: $RAPIDAPI_KEY" \
  -H "X-RapidAPI-Host: usaspending-recompete-radar.p.rapidapi.com" \
  -d '{"limit": 10}'
```

## Sample response excerpt (`POST /v1/recompetes`, live 2026-12-22 UTC)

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
    "by_priority": {"ENGAGE_NOW": 419, "TRACK": 1106, "PIPELINE": 449},
    "avg_recompete_score": 72.5,
    "max_recompete_score": 100.0,
    "returned": 10,
    "sort_by": "recompete_score"
  },
  "recompetes": [
    {
      "rank": 1,
      "award_id": "DEAC0584OR21400",
      "incumbent": "LOCKHEED MARTIN SERVICES, LLC",
      "awarding_agency": "Department of Energy",
      "awarding_sub_agency": "Department of Energy",
      "contract_award_type": "DEFINITIVE CONTRACT",
      "naics": {"code": "561210", "description": "FACILITIES SUPPORT SERVICES"},
      "award_amount": 20646113720.09,
      "start_date": "1984-04-30",
      "end_date": "2027-02-28",
      "days_until_expiration": 68,
      "recompete_score": 100.0,
      "priority": "ENGAGE_NOW",
      "score_breakdown": {
        "value_points": 40.0, "timing_points": 30.0, "term_points": 15.0, "award_type_points": 15.0,
        "raw_total": 100.0, "recompete_score": 100.0,
        "formula": "value_points + timing_points + term_points + award_type_points"
      },
      "recommended_action": {
        "code": "ENGAGE_NOW", "priority": "P1", "timeframe_days": 14,
        "summary": "High-value contract expiring inside the recompete sweet spot. Open the capture now: identify the requiring activity's contracting office and the incumbent's re-bid position.",
        "steps": [
          "Open the award on USAspending (https://www.usaspending.gov/award/CONT_AWD_DEAC0584OR21400_8900_-NONE-_-NONE-) and confirm the scope (FACILITIES SUPPORT SERVICES).",
          "Contact the contracting office at Department of Energy for the recompete acquisition plan and market-research notice.",
          "Watch SAM.gov / FPDS for a presolicitation notice and map the incumbent's teaming partners.",
          "Run a bid/no-bid review within 14 days and assign a capture owner."
        ]
      },
      "links": {"usaspending": "https://www.usaspending.gov/award/CONT_AWD_DEAC0584OR21400_8900_-NONE-_-NONE-"}
    }
  ],
  "scan": {
    "universe_total": 42588, "universe_cap": 50000, "universe_max_page": 426,
    "first_window_page": 355, "pages_probed": 16, "pages_fetched": 24,
    "pages_in_window": 21, "contracts_in_window": 1974, "truncated": false,
    "slice_cache_hit": false, "slice_cache_ttl_seconds": 3600.0
  }
}
```

Full real responses: see `docs/SAMPLE_OUTPUT.md`.

## Error codes

| HTTP | Meaning |
| --- | --- |
| 200 | OK |
| 401 | Missing/invalid `X-RapidAPI-Proxy-Secret` (only when the server has `RAPIDAPI_PROXY_SECRET` set) |
| 422 | Invalid input (bad window, limit out of range, invalid NAICS, unknown agency), filter universe above the 50,000-result cap, or the USAspending API rejected the query |
| 503 | USAspending API failed / timed out / persistent edge 403 (after retries) |

## RapidAPI publish checklist

1. Deploy the service (Render free — `render.yaml` included — or Docker).
2. Confirm `GET https://<service>/health` returns `{"status":"ok"}`.
3. In RapidAPI Studio: **Add API → Import OpenAPI** with `docs/openapi.json`.
4. Set the base URL to `https://<service>` and add the proxy-secret header (optional but recommended).
5. Create the three plans above (Free / Pro / Ultra) and attach the endpoints.
6. Run the RapidAPI "test endpoint" console against `/health`, `/v1/recompetes` with the sample body in this
   document, and `/v1/agency-pipeline`.

## Notes / FAQ

- **Is anything stored?** No database, no logging of query contents. Upstream pages and the window slice are
  cached in-process (default 1 h — configurable) to share one scan across the three endpoints.
- **Does the free Render instance sleep?** Yes — Render free web services spin down after ~15 minutes of
  inactivity, so the first request after idle can take ~30–60 s, plus the scan time when the slice cache is cold.
- **Why is the default `min_award_amount` $30M?** USAspending's award search caps page-based pagination at 50,000
  results. A $30M floor leaves ~42,600 contracts in the universe, which the radar can page through. Use
  `awarding_agency` / `naics_codes` to go smaller.
- **Why does the first call take longer?** The radar has to probe USAspending pages sorted by `End Date` to find
  where the window starts (USAspending cannot filter by end date). The `scan` block reports exactly what was
  fetched; the slice is then cached for an hour.
- **What does `truncated: true` mean?** The scan hit the `MAX_WINDOW_PAGES` safety cap (default 60 pages = 6,000
  contracts) before the window ended. Narrow the window or the filters.
- **How fresh is the data?** USAspending is the official federal spending record and is updated as agencies
  submit award actions; treat it as authoritative-but-revisable and confirm on USAspending.gov / SAM.gov.
