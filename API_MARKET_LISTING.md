# API.market Listing — USAspending Federal Contract Recompete Radar API

> Status (2026-12-25): submitted to API.market — **In Review** (re-submitted 2026-12-24). Active plans: **Free trial** $0 · 50 calls / 7 days (HARD) · **Pro** $19/mo · 1,000 · **Ultra** $49/mo · 5,000. Live health: https://usaspending-recompete-radar-api.onrender.com/health · Catalog: https://tehygh-hue.github.io/b2b-api-mcp-hub/#usaspending-recompete-radar

English listing copy for API.market (20% fee, same-day payout, auto-generated MCP endpoint from OpenAPI).

## Listing fields

| Field | Value |
| --- | --- |
| **Name** | USAspending Federal Contract Recompete Radar API |
| **Tagline** | Find US federal contracts expiring in 30–180 days — recompete_score 0–100, incumbent, agency, next action, MCP-ready |
| **Category** | Business / Data (secondary: Government, Sales Intelligence) |
| **Tags** | usaspending, federal contracts, govcon, recompete, government contracting, procurement, incumbent, naics, psc, bid intelligence, sales leads, mcp, ai-agent |
| **OpenAPI spec** | `docs/openapi.json` (OpenAPI 3.1, stable operationIds) |
| **Base URL for listing** | `https://usaspending-recompete-radar-api.onrender.com` |
| **Health check** | `GET /health` |
| **Auth** | API.market managed key (the header API.market shows in your dashboard, e.g. `Authorization: Bearer $API_MARKET_KEY`) |

## Short description (≤ 160 chars)

Find US federal contracts expiring in 30–180 days from USAspending. recompete_score 0–100, incumbent, agency, next action.

## Long description

**One call turns the official USAspending.gov award data into a GovCon recompete lead feed.**

USAspending Federal Contract Recompete Radar API reads the public, keyless **USAspending.gov API v2** award
search (contracts only — award type codes A/B/C/D) and finds the federal contracts whose current period of
performance ends inside a configurable window — by default **30–180 days from today**. Each contract comes
back scored, explained and with the next action for your capture team or AI agent.

### What you get

- **`recompete_score` (0–100)** with an auditable `score_breakdown`:
  `value_points (0–40) + timing_points (0–30) + term_points (0–15) + award_type_points (0–15)`
  - `value_points` = `40 × clamp(log10(award_amount / $1M) / 3, 0, 1)` → $1M = 0, $30M ≈ 19.7, $100M ≈ 26.7, $1B = 40
  - `timing_points` = proximity to the 60–120-day recompete sweet spot (30 in the sweet spot, 10 at ≤30 days, 30→12 over 120–180 days)
  - `term_points` = `15 × clamp(term_days / 1826, 0, 1)` (5-year period of performance = 15)
  - `award_type_points` = DEFINITIVE CONTRACT 15 · DELIVERY ORDER 11 · BPA CALL 8 · PURCHASE ORDER 5 · other 7
- **`priority`** + **`recommended_action`**: `ENGAGE_NOW` (score ≥ 80) → `TRACK` (65–79.9) → `PIPELINE` (< 65),
  each with a priority code, timeframe (`timeframe_days`), summary and concrete `steps[]`.
- **`days_until_expiration`** and **`end_date`** — the days left and the period-of-performance end date.
- **`incumbent`** (current recipient), **`awarding_agency`**, **`awarding_sub_agency`**, **`naics`**, **`psc`**,
  **`award_amount`**, **`contract_award_type`**, `description` and a **`links.usaspending`** deep link.
- **`summary`** — contracts in window, total expiring value, median award, incumbent count, agency count,
  priority counts, average/max score.
- **`scan`** — universe size, pages probed/fetched, `truncated`, `slice_cache_hit`, `retrieved_at`.

### Endpoints

| Method | Path | operationId (MCP tool name) | What it does |
| --- | --- | --- | --- |
| GET | `/health` | `health_check` | Liveness probe |
| POST | `/v1/recompetes` | `recompete_radar` | Ranked recompete leads expiring in the window (filters: agency / NAICS / min amount; sort: score / days / amount) |
| POST | `/v1/agency-pipeline` | `agency_recompete_pipeline` | Expiring contract value grouped by awarding agency (`toptier`) or sub-agency (`subtier`) |
| POST | `/v1/incumbent-exposure` | `incumbent_recompete_exposure` | Incumbents ranked by the contract value they hold that expires inside the window |

### MCP-ready (AI agents can call and pay per call)

The OpenAPI spec uses stable `operationId`s, complete JSON schemas and rich descriptions, so API.market can
auto-generate an MCP endpoint (Streamable HTTP). The operations become these MCP tools:

| MCP tool | Input |
| --- | --- |
| `recompete_radar` | `{window_start_days?, window_end_days?, min_award_amount?, awarding_agency?, naics_codes?, limit?, sort_by?, include_breakdown?}` |
| `agency_recompete_pipeline` | `{window_start_days?, window_end_days?, min_award_amount?, awarding_agency?, naics_codes?, group_by?, limit?, include_top_contracts?}` |
| `incumbent_recompete_exposure` | `{window_start_days?, window_end_days?, min_award_amount?, awarding_agency?, naics_codes?, limit?, min_exposure_amount?, recipient_contains?, include_top_contracts?}` |
| `health_check` | none |

Suggested MCP tool description overrides (if API.market lets you edit them):

> **recompete_radar** — Find US federal contracts (USAspending.gov API v2, contracts only) that expire inside a window (default today+30 to today+180 days) and return ranked recompete leads: recompete_score 0–100, days_until_expiration, incumbent, awarding agency/sub-agency, NAICS/PSC, award amount, priority (ENGAGE_NOW/TRACK/PIPELINE), recommended_action steps and a USAspending link.

> **agency_recompete_pipeline** — Group the expiring contracts in the window by awarding agency (toptier) or sub-agency (subtier) and rank by total expiring value with share, avg/max recompete score, priority counts and top contracts.

> **incumbent_recompete_exposure** — Rank incumbents (recipients) by the total contract value they hold that expires inside the window — exposure_value, exposure_band (CRITICAL/HIGH/MEDIUM/LOW), priority counts, top agencies and contracts.

Every response is a self-describing JSON envelope: `api_version`, `service`, `endpoint`, `request_id`,
`generated_at`, then `window`, the result fields, `scan`, `scoring_model`, `data_source` and `disclaimer`.
No state is stored between calls and no login is needed.

## Pricing plans (API.market)

| Plan | Price | Quota | Notes |
| --- | --- | --- | --- |
| **Free trial** | $0 | 50 calls / 7 days (HARD) | Evaluation, one window slice |
| **Pro** | $19 / mo | 1,000 requests / month | Capture teams / SDR pipelines (iterating filters over the shared window slice is cheap) |
| **Ultra** | $49 / mo | 5,000 requests / month | Agencies of record, bid-intelligence products, agents |

Suggested rate limit: Free 1 req/s, Pro/Ultra 5 req/s.

## Example requests

### Default 30–180 day recompete radar

```bash
curl -X POST "https://usaspending-recompete-radar-api.onrender.com/v1/recompetes" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $API_MARKET_KEY" \
  -d '{"limit": 10}'
```

### Filter: Department of Defense, NAICS 541512 (Computer Systems Design)

```bash
curl -X POST "https://usaspending-recompete-radar-api.onrender.com/v1/recompetes" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $API_MARKET_KEY" \
  -d '{"awarding_agency": "Department of Defense", "naics_codes": ["541512"], "limit": 10}'
```

### Agency pipeline by sub-agency

```bash
curl -X POST "https://usaspending-recompete-radar-api.onrender.com/v1/agency-pipeline" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $API_MARKET_KEY" \
  -d '{"group_by": "subtier", "limit": 10}'
```

### Incumbent exposure

```bash
curl -X POST "https://usaspending-recompete-radar-api.onrender.com/v1/incumbent-exposure" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $API_MARKET_KEY" \
  -d '{"limit": 10}'
```

> The auth header name above is an example — use the exact header API.market shows for your listing. The
> service itself only checks the optional `X-RapidAPI-Proxy-Secret` header when `RAPIDAPI_PROXY_SECRET` is set,
> so the same deployment works behind both marketplaces.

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
      "generated_internal_id": "CONT_AWD_DEAC0584OR21400_8900_-NONE-_-NONE-",
      "incumbent": "LOCKHEED MARTIN SERVICES, LLC",
      "awarding_agency": "Department of Energy",
      "awarding_sub_agency": "Department of Energy",
      "agency_slug": "department-of-energy",
      "contract_award_type": "DEFINITIVE CONTRACT",
      "naics": {"code": "561210", "description": "FACILITIES SUPPORT SERVICES"},
      "psc": {"code": "M181", "description": "OPER OF GOVT R&D GOCO FACILITIES"},
      "description": "MANAGEMENT AND OPERATION OF Y-12 PLANT AND OTHER PROGRAMS",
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
      "links": {"usaspending": "https://www.usaspending.gov/award/CONT_AWD_DEAC0584OR21400_8900_-NONE-_-NONE-"}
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
    "slice_cache_hit": false,
    "slice_cache_ttl_seconds": 3600.0
  }
}
```

Full real responses for every endpoint: `docs/SAMPLE_OUTPUT.md`.

## Scoring model (v1.0)

```
recompete_score = value_points + timing_points + term_points + award_type_points   (0–100)

value_points       0–40   40 * clamp(log10(award_amount / 1,000,000) / 3, 0, 1)
timing_points      0–30   days<=30: 10 · 30–60: linear 10→30 · 60–120: 30 (sweet spot) ·
                          120–180: linear 30→12 · 180–365: linear 12→5 · 365–730: linear 5→0
term_points        0–15   15 * clamp(term_days / 1826, 0, 1)
award_type_points  0–15   DEFINITIVE CONTRACT 15 · DELIVERY ORDER 11 · BPA CALL 8 · PURCHASE ORDER 5 · other 7

priority:  ENGAGE_NOW >= 80   ·   TRACK 65–79.9   ·   PIPELINE < 65
exposure_band (incumbent-exposure): CRITICAL >= $1B · HIGH >= $250M · MEDIUM >= $50M · LOW < $50M
```

Every contract carries its `score_breakdown` (components + inputs + formula), so clients can re-weight.

### What it can and cannot do (be honest with buyers)

- **Coverage floor:** the scan universe is contracts with `award_amount >= min_award_amount` (default **$30,000,000** →
  ~42,600 contracts). This keeps the filter universe under the USAspending **50,000-result pagination cap**; a
  universe above the cap returns HTTP 422 with a hint. Lower `min_award_amount` only together with
  `awarding_agency` / `naics_codes` filters that shrink the universe below the cap.
- **Why the default window is 30–180 days:** it is the recompete "sweet spot" for capture teams. Any window
  `[window_start_days, window_end_days]` within 0–730 days works.
- **USAspending has no end-date filter:** the API sorts by `End Date` and probes pages to find the window
  (see `scan` telemetry: universe size, pages probed/fetched). The first call for a window scans the upstream
  API (tens of seconds); repeats hit the in-process 1-hour slice cache.
- **Data lag:** USAspending award data is revised; `End Date` is the period-of-performance current end date
  for contracts and can change when an option is exercised. `Award Amount` is the USAspending "Award Amount".
  Award IDs can repeat across different IDV orders — the unique key is `generated_internal_id`.
- **Informational only** — not a guarantee of a recompete or of eligibility. Verify every lead on USAspending.gov
  and SAM.gov.
- Independent tool. Not affiliated with or endorsed by the U.S. Department of the Treasury or USAspending.gov.

## Error codes

| HTTP | Meaning |
| --- | --- |
| 200 | OK |
| 401 | Missing/invalid `X-RapidAPI-Proxy-Secret` (only when `RAPIDAPI_PROXY_SECRET` is set on the server) |
| 422 | Invalid input (bad window, limit out of range, invalid NAICS, unknown agency), filter universe above the 50,000-result cap, or the USAspending API rejected the query |
| 503 | USAspending API failed / timed out / persistent edge 403 (after retries) |

## API.market publish checklist

1. Deploy the service (Render free — `render.yaml` included — or Docker) and confirm `GET /health` → `{"status":"ok"}`.
2. In API.market dashboard: **Create API → Import from OpenAPI** and upload `docs/openapi.json` (or paste the deployed `/openapi.json`).
3. Set base URL to `https://<service>` and configure auth as API.market requires.
4. Check that API.market auto-generated the MCP endpoint and exposes the 4 tools (`health_check`,
   `recompete_radar`, `agency_recompete_pipeline`, `incumbent_recompete_exposure`).
5. Create the plans (Free trial $0 · 50 calls / 7 days HARD limit · Pro $19 1,000/mo · Ultra $49 5,000/mo).
6. Test an end-to-end call through the marketplace and through the MCP endpoint.

## Notes

- **Stateless / no retention:** requests are processed in memory only. Upstream pages and the window slice are
  cached in-process (`SLICE_CACHE_TTL_SECONDS`, `PAGE_CACHE_TTL_SECONDS`, default 1 h) so the three endpoints
  share one scan.
- **Render free tier:** sleeps after ~15 min idle; the first call can take ~30–60 s to wake, plus the scan time
  if the window slice cache is cold.
- **Politeness / throttling:** USAspending's edge intermittently answers HTTP 403 to concurrent request bursts;
  the client backs off and retries (`max_retries=3`) and `UPSTREAM_CONCURRENCY` defaults to 4.
- **Not affiliated** with USAspending.gov or the U.S. Department of the Treasury.
