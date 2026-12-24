"""USAspending Federal Contract Recompete Radar API — FastAPI entry point.

API.market / RapidAPI / Zyla ready: every business endpoint is a plain JSON POST and the
OpenAPI 3.1 schema is served at /openapi.json (a static copy lives in docs/openapi.json with
stable operationIds that become MCP tool names).
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any, Iterator

import httpx
from fastapi import Body, Depends, FastAPI, HTTPException, Request

from . import API_NAME, __version__
from .radar import (
    WindowQuery,
    WindowSlice,
    clear_slice_cache,
    get_window_slice,
    today_utc,
)
from .schemas import AgencyPipelineRequest, IncumbentExposureRequest, RecompetesRequest
from .scoring import (
    DEFAULT_MIN_AWARD_AMOUNT,
    SCORING_MODEL,
    InputError,
    build_agency_pipeline,
    build_incumbent_exposure,
    build_recompetes,
    resolve_agency_name,
    score_contracts,
)
from .sources import (
    AWARD_TYPE_CODES,
    MAX_RESULT_LIMIT,
    USER_AGENT,
    UsaSpendingClient,
    UpstreamInputError,
    SourceError,
    clear_cache as clear_source_cache,
    env_float,
)

SOURCES = ["usaspending_award_search", "usaspending_award_count", "usaspending_toptier_agencies"]

DISCLAIMER = (
    "Informational federal procurement intelligence from the public USAspending.gov API v2 "
    "(contracts only, award type codes A/B/C/D). Award data can lag, be revised or be incomplete; "
    "verify every lead on USAspending.gov and SAM.gov before acting. Independent tool, not "
    "affiliated with or endorsed by the U.S. Department of the Treasury or USAspending.gov."
)

DATA_SOURCE = {
    "provider": "USAspending.gov API v2 (U.S. Department of the Treasury, Bureau of the Fiscal Service)",
    "award_search_endpoint": "POST https://api.usaspending.gov/api/v2/search/spending_by_award/",
    "award_count_endpoint": "POST https://api.usaspending.gov/api/v2/search/spending_by_award_count/",
    "agencies_endpoint": "GET https://api.usaspending.gov/api/v2/references/toptier_agencies/",
    "award_type_codes": AWARD_TYPE_CODES,
    "auth": "none (public keyless API)",
    "fields": "Award ID, Recipient Name, Start Date, End Date, Award Amount, Awarding Agency/Sub Agency, "
    "Description, generated_internal_id, NAICS, PSC, Contract Award Type",
}

DESCRIPTION = """
**Find the US federal contracts that are about to expire inside a recompete window — and get a 0–100 score plus the next sales action for each one.**

USAspending Federal Contract Recompete Radar API reads the official, keyless **USAspending.gov API v2**
award search (contracts only: award type codes A/B/C/D) and turns it into a GovCon / B2B sales lead feed:
which contracts expire in **30–180 days** (configurable), who the incumbent is, what the awarding agency
and NAICS/PSC are, how large the contract is, and what your capture team (or an AI agent) should do first.

### What you get

- **`recompete_score` (0–100)** — an auditable, deterministic score per contract:
  `value_points (0–40) + timing_points (0–30) + term_points (0–15) + award_type_points (0–15)`
  - `value_points` = `40 × clamp(log10(award_amount / $1M) / 3, 0, 1)` → $1M = 0, $30M ≈ 19.7, $100M ≈ 26.7, $1B = 40
  - `timing_points` = proximity to the 60–120 day recompete sweet spot (30 inside 60–120 days, 10 at ≤30 days, 12→5 over 180–365 days)
  - `term_points` = `15 × clamp(term_days / 1826, 0, 1)` (a 5-year period of performance = 15)
  - `award_type_points` = DEFINITIVE CONTRACT 15 · DELIVERY ORDER 11 · BPA CALL 8 · PURCHASE ORDER 5 · other 7
- **`days_until_expiration`** and **`end_date`** — current period-of-performance end date and the days left.
- **`priority`** with an immediate action recommendation + concrete `steps[]`:
  `ENGAGE_NOW` (score ≥ 80) → `TRACK` (65–79.9) → `PIPELINE` (< 65).
- **`incumbent`**, **`awarding_agency`** / **`awarding_sub_agency`**, **`naics`**, **`psc`**, **`award_amount`**,
  **`contract_award_type`**, `description` and a **`links.usaspending`** deep link to the award.
- **`score_breakdown`** — every component and input so the score can be audited and re-weighted by clients.

### Endpoints

| Method | Path | operationId (MCP tool name) | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | `health_check` | Liveness probe |
| GET | `/` | `service_index` | Service metadata + endpoint list |
| POST | `/v1/recompetes` | `recompete_radar` | Ranked recompete leads expiring in the window (filter by agency / NAICS / min amount) |
| POST | `/v1/agency-pipeline` | `agency_recompete_pipeline` | Expiring contract value grouped by awarding agency (toptier) or sub-agency (subtier) |
| POST | `/v1/incumbent-exposure` | `incumbent_recompete_exposure` | Incumbents ranked by the contract value they have expiring inside the window |

### How the window scan works (honest limits)

USAspending's award search cannot filter by period-of-performance end date — it can only **sort** by
`End Date`. The radar therefore sizes a filter universe with the award-count endpoint (contracts with
`award_amount >= min_award_amount`, default **$30,000,000** → ~42,600 contracts), parallel-probes the
pages sorted by `End Date` ascending to find where the window starts, and then fetches pages until the
window ends. Because the USAspending page-based pagination cap is **50,000 results**, a filter universe
above that cap is rejected with HTTP 422 — raise `min_award_amount` or narrow with `awarding_agency` /
`naics_codes`.

The fetched window slice is cached in-process (default 1 h) and shared by the three endpoints, so the
first call on a new window is slower (it scans USAspending) and repeat calls are instant.
`scan.truncated` is `true` when the opt-in `MAX_WINDOW_PAGES` safety cap was hit.

### Sources

USAspending.gov API v2 — `spending_by_award`, `spending_by_award_count` and `references/toptier_agencies`.
Public, keyless, no login. Stateless: nothing is stored between calls beyond an in-process TTL cache.
"""

from .openapi_examples import RESPONSE_EXAMPLES


app = FastAPI(
    title="USAspending Federal Contract Recompete Radar API",
    version=__version__,
    description=DESCRIPTION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    contact={"name": "USAspending Federal Contract Recompete Radar API"},
    license_info={"name": "Commercial API - API.market listing"},
    servers=[{"url": "/", "description": "Current host (API.market gateway or direct deployment)"}],
    openapi_tags=[
        {"name": "health", "description": "Liveness and service info"},
        {"name": "recompete", "description": "Recompete window scanning, agency pipeline and incumbent exposure"},
    ],
)

def _install_openapi_examples(application: FastAPI) -> None:
    """Attach media-type-level 200 response examples (trimmed real live responses, 2026-12-25)."""
    base_openapi = application.openapi

    def custom_openapi():
        if application.openapi_schema:
            return application.openapi_schema
        schema = base_openapi()
        paths = schema.get("paths", {})
        for key, example in RESPONSE_EXAMPLES.items():
            method, _, path = key.partition(" ")
            operation = (paths.get(path) or {}).get(method.lower())
            if operation is None:
                continue
            responses = operation.setdefault("responses", {})
            content = responses.setdefault("200", {}).setdefault("content", {}).setdefault("application/json", {})
            content.setdefault("example", example)
        return schema

    application.openapi = custom_openapi


_install_openapi_examples(app)



def verify_proxy_secret(request: Request) -> None:
    """Optional RapidAPI gateway check.

    When ``RAPIDAPI_PROXY_SECRET`` is set in the environment, requests must carry the matching
    ``X-RapidAPI-Proxy-Secret`` header (RapidAPI sends this automatically for secret-protected APIs).
    When the variable is unset the check is disabled. The header is read from the raw
    request so it does not appear as an input parameter in the public OpenAPI schema.
    """
    expected = os.environ.get("RAPIDAPI_PROXY_SECRET")
    if not expected:
        return
    supplied = request.headers.get("X-RapidAPI-Proxy-Secret")
    if not supplied or supplied != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing X-RapidAPI-Proxy-Secret header.")


def get_source_client() -> Iterator[UsaSpendingClient]:
    """FastAPI dependency: an httpx-backed USAspending client scoped to one request.

    Tests override this dependency with an ``httpx.MockTransport`` client.
    """
    timeout = httpx.Timeout(30.0, connect=10.0)
    with httpx.Client(
        timeout=timeout,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
    ) as http:
        yield UsaSpendingClient(http)


def _envelope(endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "api_version": __version__,
        "service": API_NAME,
        "endpoint": endpoint,
        "request_id": uuid.uuid4().hex[:12],
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        **payload,
    }


def _handle_errors(fn, *args, **kwargs) -> dict[str, Any]:
    try:
        return fn(*args, **kwargs)
    except (InputError, UpstreamInputError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SourceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _window_query(request: Any, client: UsaSpendingClient) -> WindowQuery:
    agency = None
    if request.awarding_agency:
        agency = resolve_agency_name(client.toptier_agencies(), request.awarding_agency)
    return WindowQuery(
        as_of=today_utc(),
        window_start_days=request.window_start_days,
        window_end_days=request.window_end_days,
        min_award_amount=request.min_award_amount,
        awarding_agency=agency,
        naics_codes=tuple(request.naics_codes or ()),
    )


def _window_block(q: WindowQuery) -> dict[str, Any]:
    return {
        "as_of": q.as_of.isoformat(),
        "start_date": q.window_start.isoformat(),
        "end_date": q.window_end.isoformat(),
        "window_start_days": q.window_start_days,
        "window_end_days": q.window_end_days,
        "used_min_award_amount": q.min_award_amount,
        "used_awarding_agency": q.awarding_agency,
        "used_naics_codes": list(q.naics_codes),
    }


def _scan_block(sl: WindowSlice) -> dict[str, Any]:
    s = sl.stats
    return {
        "universe_total": s.get("universe_total"),
        "universe_cap": MAX_RESULT_LIMIT,
        "universe_max_page": s.get("max_page"),
        "first_window_page": s.get("first_window_page"),
        "pages_probed": s.get("pages_probed", 0),
        "pages_fetched": s.get("pages_fetched", 0),
        "pages_in_window": s.get("pages_in_window", 0),
        "contracts_in_window": s.get("contracts_in_window", len(sl.rows)),
        "truncated": bool(s.get("truncated", False)),
        "retrieved_at": s.get("retrieved_at"),
        "slice_cache_hit": sl.cache_hit,
        "slice_cache_ttl_seconds": env_float("SLICE_CACHE_TTL_SECONDS", 3600.0),
    }


# --------------------------------------------------------------------------- #
# Health / index
# --------------------------------------------------------------------------- #
@app.get(
    "/",
    tags=["health"],
    summary="Service index",
    operation_id="service_index",
    description="Service metadata, version, endpoint list and usage notes.",
)
def root() -> dict[str, Any]:
    return {
        "service": API_NAME,
        "name": "USAspending Federal Contract Recompete Radar API",
        "version": __version__,
        "description": (
            "Detects US federal contracts expiring inside a recompete window (30–180 days by default) "
            "from the official USAspending.gov API v2, scores them (recompete_score 0–100) and returns "
            "sales actions (ENGAGE_NOW / TRACK / PIPELINE) for GovCon and AI-agent pipelines."
        ),
        "docs": "/docs",
        "openapi": "/openapi.json",
        "endpoints": [
            "GET /health",
            "POST /v1/recompetes",
            "POST /v1/agency-pipeline",
            "POST /v1/incumbent-exposure",
        ],
        "sources": SOURCES,
        "scoring": SCORING_MODEL,
        "disclaimer": DISCLAIMER,
    }


@app.get(
    "/health",
    tags=["health"],
    summary="Health check",
    operation_id="health_check",
    description="Liveness probe. Returns status, service name, version and the live source list.",
)
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": API_NAME,
        "version": __version__,
        "sources": SOURCES,
    }


# --------------------------------------------------------------------------- #
# POST /v1/recompetes
# --------------------------------------------------------------------------- #
def _recompetes_response(request: RecompetesRequest, client: UsaSpendingClient) -> dict[str, Any]:
    q = _window_query(request, client)
    sl = get_window_slice(client, q)
    scored = score_contracts(sl.rows, q.as_of)
    result = build_recompetes(
        scored,
        limit=request.limit,
        sort_by=request.sort_by,
        include_breakdown=request.include_breakdown,
    )
    result["summary"]["used_min_award_amount"] = q.min_award_amount
    result["summary"]["used_awarding_agency"] = q.awarding_agency
    result["summary"]["used_naics_codes"] = list(q.naics_codes)
    return {
        "window": _window_block(q),
        **result,
        "scan": _scan_block(sl),
        "scoring_model": SCORING_MODEL,
        "data_source": DATA_SOURCE,
        "disclaimer": DISCLAIMER,
    }


@app.post(
    "/v1/recompetes",
    tags=["recompete"],
    summary="Ranked recompete leads expiring inside the window",
    operation_id="recompete_radar",
    description=(
        "Scan USAspending contracts (award type codes A/B/C/D) whose period-of-performance end date falls "
        "inside `[today + window_start_days, today + window_end_days]` (default 30–180 days) and return the "
        "top `limit` contracts ranked by `recompete_score` (0–100) or by soonest expiration / largest amount. "
        "Each lead carries `days_until_expiration`, `incumbent`, `awarding_agency`, `awarding_sub_agency`, "
        "`naics`, `psc`, `award_amount`, `contract_award_type`, `priority` (ENGAGE_NOW / TRACK / PIPELINE), "
        "`recommended_action` with steps, `score_breakdown`, a USAspending deep link, plus a window `summary` "
        "and `scan` telemetry. Optional filters: `awarding_agency`, `naics_codes`, `min_award_amount` "
        "(default $30M — the USAspending filter universe must stay under the 50,000-result pagination cap)."
    ),
    dependencies=[Depends(verify_proxy_secret)],
    response_description=(
        "Window summary, ranked recompete leads with recompete_score, priority, recommended_action and "
        "score_breakdown, plus scan telemetry and the scoring model."
    ),
)
def recompetes(
    request: RecompetesRequest = Body(...),
    sc: UsaSpendingClient = Depends(get_source_client),
) -> dict[str, Any]:
    payload = _handle_errors(_recompetes_response, request, sc)
    return _envelope("recompetes", payload)


# --------------------------------------------------------------------------- #
# POST /v1/agency-pipeline
# --------------------------------------------------------------------------- #
def _agency_pipeline_response(request: AgencyPipelineRequest, client: UsaSpendingClient) -> dict[str, Any]:
    q = _window_query(request, client)
    sl = get_window_slice(client, q)
    scored = score_contracts(sl.rows, q.as_of)
    result = build_agency_pipeline(
        scored,
        group_by=request.group_by,
        limit=request.limit,
        include_top_contracts=request.include_top_contracts,
    )
    return {
        "window": _window_block(q),
        **result,
        "scan": _scan_block(sl),
        "scoring_model": SCORING_MODEL,
        "data_source": DATA_SOURCE,
        "disclaimer": DISCLAIMER,
    }


@app.post(
    "/v1/agency-pipeline",
    tags=["recompete"],
    summary="Expiring contract value grouped by awarding agency or sub-agency",
    operation_id="agency_recompete_pipeline",
    description=(
        "Group the contracts expiring inside the window by awarding agency (`group_by='toptier'`, e.g. "
        "Department of Defense) or awarding sub-agency (`group_by='subtier'`, e.g. Department of the Navy) "
        "and rank the groups by total expiring value. Each group carries `expiring_contracts`, "
        "`total_expiring_value`, `share_of_window_value`, `avg_recompete_score`, `max_recompete_score`, "
        "`by_priority` counts and (optionally) the top 3 contracts. Use it to see which agency budgets "
        "are up for recompete first."
    ),
    dependencies=[Depends(verify_proxy_secret)],
    response_description="Agency (or sub-agency) pipeline ranked by expiring contract value, with priority counts and top contracts.",
)
def agency_pipeline(
    request: AgencyPipelineRequest = Body(...),
    sc: UsaSpendingClient = Depends(get_source_client),
) -> dict[str, Any]:
    payload = _handle_errors(_agency_pipeline_response, request, sc)
    return _envelope("agency_pipeline", payload)


# --------------------------------------------------------------------------- #
# POST /v1/incumbent-exposure
# --------------------------------------------------------------------------- #
def _incumbent_exposure_response(
    request: IncumbentExposureRequest, client: UsaSpendingClient
) -> dict[str, Any]:
    q = _window_query(request, client)
    sl = get_window_slice(client, q)
    scored = score_contracts(sl.rows, q.as_of)
    result = build_incumbent_exposure(
        scored,
        limit=request.limit,
        min_exposure_amount=request.min_exposure_amount,
        recipient_contains=request.recipient_contains,
        include_top_contracts=request.include_top_contracts,
    )
    return {
        "window": _window_block(q),
        **result,
        "scan": _scan_block(sl),
        "scoring_model": SCORING_MODEL,
        "data_source": DATA_SOURCE,
        "disclaimer": DISCLAIMER,
    }


@app.post(
    "/v1/incumbent-exposure",
    tags=["recompete"],
    summary="Incumbents ranked by contract value expiring inside the window",
    operation_id="incumbent_recompete_exposure",
    description=(
        "Group the contracts expiring inside the window by incumbent (USAspending recipient name) and rank "
        "incumbents by `exposure_value` — the total award value they hold that is up for recompete inside "
        "the window. Each incumbent carries `expiring_contracts`, `exposure_value`, "
        "`share_of_window_value`, `exposure_band` (CRITICAL >= $1B, HIGH >= $250M, MEDIUM >= $50M, LOW), "
        "`avg_recompete_score`, `max_recompete_score`, `by_priority` counts, `top_agencies` and (optionally) "
        "the top 3 contracts. Optional filters: `recipient_contains`, `min_exposure_amount`."
    ),
    dependencies=[Depends(verify_proxy_secret)],
    response_description="Incumbents ranked by expiring (exposure) value, with exposure band, priority counts and top contracts.",
)
def incumbent_exposure(
    request: IncumbentExposureRequest = Body(...),
    sc: UsaSpendingClient = Depends(get_source_client),
) -> dict[str, Any]:
    payload = _handle_errors(_incumbent_exposure_response, request, sc)
    return _envelope("incumbent_exposure", payload)


def clear_all_caches() -> None:
    """Clear both the upstream page cache and the window slice cache."""
    clear_source_cache()
    clear_slice_cache()
