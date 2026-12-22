"""USAspending.gov API v2 client — official, keyless US federal spending source.

Three endpoints of the public USAspending API v2 are used:

  * Award search         POST https://api.usaspending.gov/api/v2/search/spending_by_award/
                         Filtered, sorted (by "End Date" ascending) award pages — contracts only
                         (award type codes A/B/C/D).
  * Award count          POST https://api.usaspending.gov/api/v2/search/spending_by_award_count/
                         Number of contracts matching a filter (used to size the universe).
  * Toptier agencies     GET  https://api.usaspending.gov/api/v2/references/toptier_agencies/
                         Canonical agency names for the optional `awarding_agency` filter.

Nothing is stored server side; upstream page responses are cached in-process for a short TTL
so the three endpoints share one fetched window slice.
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

import httpx

USER_AGENT = "usaspending-recompete-radar-api/1.0 (+https://api.market)"

SEARCH_URL = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
COUNT_URL = "https://api.usaspending.gov/api/v2/search/spending_by_award_count/"
TOPTIER_AGENCIES_URL = "https://api.usaspending.gov/api/v2/references/toptier_agencies/"

# Contract award type codes only (A/B/C/D). Grants, loans, IDVs etc. are excluded on purpose:
# a recompete radar is about expiring contracts.
AWARD_TYPE_CODES = ["A", "B", "C", "D"]

PAGE_LIMIT = 100  # USAspending max `limit` per page
MAX_RESULT_LIMIT = 50_000  # USAspending page-based pagination cap (page * limit)

# Fields requested from the award search endpoint. "End Date" is the period-of-performance
# current end date for contracts and is the sort key of the radar scan.
FIELDS = [
    "Award ID",
    "Recipient Name",
    "Start Date",
    "End Date",
    "Award Amount",
    "Awarding Agency",
    "Awarding Sub Agency",
    "Description",
    "generated_internal_id",
    "NAICS",
    "PSC",
    "Contract Award Type",
    "naics_code",
    "psc_code",
    "agency_slug",
]

_MISSING = object()


class SourceError(Exception):
    """The upstream USAspending API failed or returned an unusable response."""


class UpstreamInputError(ValueError):
    """USAspending explicitly rejected the query (HTTP 400/422)."""


def support_cap_error(universe_total: int, min_award_amount: float) -> str:
    """Message raised when a filter universe exceeds the USAspending 50,000-result cap."""
    return (
        f"The USAspending filter universe has {universe_total:,} contracts with "
        f"min_award_amount=${min_award_amount:,.0f}, above the {MAX_RESULT_LIMIT:,}-result "
        "pagination cap of the award search API. Raise min_award_amount (the default "
        "$30,000,000 yields about 42,600 contracts) or narrow the query with awarding_agency / "
        "naics_codes."
    )


class TTLCache:
    """Tiny thread-safe in-process cache with per-entry expiry."""

    def __init__(self) -> None:
        self._data: dict[Any, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: Any) -> Any:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return _MISSING
            expires_at, value = item
            if expires_at <= time.monotonic():
                self._data.pop(key, None)
                return _MISSING
            return value

    def set(self, key: Any, value: Any, ttl: float) -> None:
        if ttl <= 0:
            return
        with self._lock:
            self._data[key] = (time.monotonic() + ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


def env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return int(float(raw))
    except ValueError:
        return default


_CACHE = TTLCache()


def clear_cache() -> None:
    _CACHE.clear()


def _short_error(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        if isinstance(body, dict):
            return str(body.get("detail") or body.get("message") or body.get("error") or body)[:240]
        return str(body)[:240]
    except ValueError:
        return (resp.text or "").strip()[:240]


def _freeze(filters: dict[str, Any]) -> str:
    return json.dumps(filters, sort_keys=True, ensure_ascii=False)


class UsaSpendingClient:
    """httpx-backed client for the public USAspending.gov API v2.

    USAspending sits behind an edge filter that intermittently answers HTTP 403 ("Access
    Denied") to concurrent request bursts. The client therefore shares a small throttle:
    a 403 pauses every thread for a short backoff before the request is retried.
    """

    def __init__(self, http: httpx.Client, cache: TTLCache | None = None, max_retries: int = 3) -> None:
        self.http = http
        self.cache = cache if cache is not None else _CACHE
        self.max_retries = max_retries
        self.count_requests = 0
        self.search_requests = 0
        self.agency_requests = 0
        self._throttle_lock = threading.Lock()
        self._throttle_until = 0.0

    # ------------------------------------------------------------------ #
    # Shared throttle (edge 403 backoff)
    # ------------------------------------------------------------------ #
    def _wait_throttle(self) -> None:
        while True:
            with self._throttle_lock:
                remaining = self._throttle_until - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(remaining, 0.5))

    def _back_off(self, seconds: float) -> None:
        with self._throttle_lock:
            self._throttle_until = max(self._throttle_until, time.monotonic() + seconds)

    # ------------------------------------------------------------------ #
    # Transport with a small retry policy for transient upstream errors
    # ------------------------------------------------------------------ #
    def _request(self, method: str, url: str, *, json_body: dict[str, Any] | None = None) -> Any:
        for attempt in range(self.max_retries + 1):
            self._wait_throttle()
            try:
                resp = self.http.request(method, url, json=json_body)
            except httpx.HTTPError as exc:
                if attempt < self.max_retries:
                    time.sleep(0.3 * (attempt + 1))
                    continue
                raise SourceError(
                    f"USAspending request failed: {exc.__class__.__name__}: {exc}"
                ) from exc

            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                time.sleep(0.4 * (attempt + 1))
                continue
            # USAspending's edge (Akamai) answers 403 "Access Denied" to concurrent request
            # bursts; it clears after a short pause, so back the whole client off and retry.
            if resp.status_code == 403 and attempt < self.max_retries:
                self._back_off(0.8 * (2 ** attempt))
                continue
            if resp.status_code in (400, 422):
                raise UpstreamInputError(f"USAspending rejected the query: {_short_error(resp)}")
            if resp.status_code != 200:
                raise SourceError(f"USAspending returned HTTP {resp.status_code}: {_short_error(resp)}")
            try:
                return resp.json()
            except ValueError as exc:
                raise SourceError("USAspending returned invalid JSON.") from exc
        raise SourceError("USAspending request failed after retries.")  # pragma: no cover

    # ------------------------------------------------------------------ #
    # Award count — how many contracts match a filter
    # ------------------------------------------------------------------ #
    def award_count(self, filters: dict[str, Any]) -> int:
        key = ("count", _freeze(filters))
        cached = self.cache.get(key)
        if cached is not _MISSING:
            return cached

        data = self._request("POST", COUNT_URL, json_body={"filters": filters, "subawards": False})
        self.count_requests += 1
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, dict) or "contracts" not in results:
            raise SourceError("USAspending count response has an unexpected shape.")
        total = int(results.get("contracts") or 0)
        self.cache.set(key, total, env_float("COUNT_CACHE_TTL_SECONDS", 3600.0))
        return total

    # ------------------------------------------------------------------ #
    # Award search page — sorted by "End Date" ascending, 100 rows per page
    # ------------------------------------------------------------------ #
    def award_page(self, page: int, filters: dict[str, Any]) -> list[dict[str, Any]]:
        key = ("page", int(page), _freeze(filters))
        cached = self.cache.get(key)
        if cached is not _MISSING:
            return cached

        body = {
            "filters": filters,
            "fields": FIELDS,
            "page": int(page),
            "limit": PAGE_LIMIT,
            "sort": "End Date",
            "order": "asc",
            "subawards": False,
        }
        data = self._request("POST", SEARCH_URL, json_body=body)
        self.search_requests += 1
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise SourceError("USAspending award search returned an unexpected response shape.")
        rows = [r for r in results if isinstance(r, dict)]
        self.cache.set(key, rows, env_float("PAGE_CACHE_TTL_SECONDS", 3600.0))
        return rows

    # ------------------------------------------------------------------ #
    # Toptier agencies — canonical names for the awarding_agency filter
    # ------------------------------------------------------------------ #
    def toptier_agencies(self) -> list[dict[str, Any]]:
        key = ("toptier_agencies",)
        cached = self.cache.get(key)
        if cached is not _MISSING:
            return cached

        data = self._request("GET", TOPTIER_AGENCIES_URL)
        self.agency_requests += 1
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise SourceError("USAspending agency reference returned an unexpected response shape.")
        agencies = [
            {
                "agency_name": a.get("agency_name"),
                "abbreviation": a.get("abbreviation"),
                "agency_slug": a.get("agency_slug"),
                "toptier_code": a.get("toptier_code"),
            }
            for a in results
            if isinstance(a, dict) and a.get("agency_name")
        ]
        self.cache.set(key, agencies, env_float("AGENCY_CACHE_TTL_SECONDS", 86400.0))
        return agencies
