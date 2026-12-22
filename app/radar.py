"""Window-slice retrieval for the Federal Contract Recompete Radar.

USAspending's award search cannot filter by period-of-performance end date — it can only
**sort** by "End Date". So the radar finds the contracts that expire inside a window with a
sorted-slice scan:

  1. Size the filter universe with ``spending_by_award_count`` (contracts only, award amount
     >= ``min_award_amount``). The USAspending page-based pagination cap is 50,000 results
     (page * limit), so the universe must stay under it; the default $30M floor keeps the
     universe around ~42,600 contracts.
  2. Parallel-probe the pages of the universe sorted by "End Date" ascending (5-way
     bracketing per round) to find the first page whose end dates reach the window start.
  3. Fetch the pages from there until page end dates pass the window end, keeping only rows
     whose "End Date" falls inside ``[as_of + window_start_days, as_of + window_end_days]``.

The resulting slice is cached in-process (``SLICE_CACHE_TTL_SECONDS``, default 1 h) and shared
by all three endpoints, so /v1/recompetes, /v1/agency-pipeline and /v1/incumbent-exposure on
the same window reuse one upstream scan.
"""

from __future__ import annotations

import concurrent.futures as cf
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .sources import (
    AWARD_TYPE_CODES,
    MAX_RESULT_LIMIT,
    PAGE_LIMIT,
    TTLCache,
    UsaSpendingClient,
    _MISSING,
    env_float,
    env_int,
    support_cap_error,
)
from .scoring import InputError

_SLICE_CACHE = TTLCache()

DEFAULT_PROBE_WIDTH = 5
DEFAULT_CONCURRENCY = 4
DEFAULT_MAX_WINDOW_PAGES = 60


def clear_slice_cache() -> None:
    _SLICE_CACHE.clear()


def today_utc() -> date:
    return datetime.now(timezone.utc).date()


@dataclass(frozen=True)
class WindowQuery:
    """Normalized radar query. ``as_of`` anchors the day-offset window."""

    as_of: date
    window_start_days: int = 30
    window_end_days: int = 180
    min_award_amount: float = 30_000_000.0
    awarding_agency: str | None = None
    naics_codes: tuple[str, ...] = ()

    @property
    def window_start(self) -> date:
        return self.as_of + timedelta(days=self.window_start_days)

    @property
    def window_end(self) -> date:
        return self.as_of + timedelta(days=self.window_end_days)

    def filters(self) -> dict[str, Any]:
        filt: dict[str, Any] = {
            "award_type_codes": list(AWARD_TYPE_CODES),
            "award_amounts": [{"lower_bound": float(self.min_award_amount)}],
        }
        if self.awarding_agency:
            filt["agencies"] = [
                {"type": "awarding", "tier": "toptier", "name": self.awarding_agency}
            ]
        if self.naics_codes:
            filt["naics_codes"] = list(self.naics_codes)
        return filt

    def cache_key(self) -> tuple[Any, ...]:
        return (
            self.as_of.isoformat(),
            int(self.window_start_days),
            int(self.window_end_days),
            round(float(self.min_award_amount), 2),
            (self.awarding_agency or "").lower(),
            tuple(self.naics_codes),
        )


@dataclass
class WindowSlice:
    """Contracts expiring inside the window plus scan telemetry."""

    query: WindowQuery
    rows: list[dict[str, Any]] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)
    cache_hit: bool = False


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _page_date_bounds(rows: list[dict[str, Any]]) -> tuple[date | None, date | None]:
    dates = [d for d in (_parse_date(r.get("End Date")) for r in rows) if d is not None]
    if not dates:
        return None, None
    return min(dates), max(dates)


def _fetch_pages(
    client: UsaSpendingClient, filters: dict[str, Any], pages: list[int], concurrency: int
) -> dict[int, list[dict[str, Any]]]:
    """Fetch the given pages in parallel through the shared client (page cache applies)."""
    pages = [int(p) for p in pages]
    if not pages:
        return {}
    if len(pages) == 1:
        return {pages[0]: client.award_page(pages[0], filters)}

    workers = max(1, min(concurrency, len(pages)))
    out: dict[int, list[dict[str, Any]]] = {}
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(client.award_page, p, filters): p for p in pages}
        try:
            for fut in cf.as_completed(futures):
                page = futures[fut]
                out[page] = fut.result()
        except BaseException:
            for fut in futures:
                fut.cancel()
            raise
    return out


# --------------------------------------------------------------------------- #
# Parallel-probe binary search for the first page that reaches the window start
# --------------------------------------------------------------------------- #
def _find_first_window_page(
    client: UsaSpendingClient,
    filters: dict[str, Any],
    max_page: int,
    target: date,
    stats: dict[str, Any],
    probe_width: int,
    concurrency: int,
) -> int | None:
    """Return the first page (1-based) whose max End Date >= target, or None if past the end."""
    lo, hi = 1, max_page
    width = max(2, probe_width)

    while True:
        span = hi - lo + 1
        if span <= width:
            pages = list(range(lo, hi + 1))
            data = _fetch_pages(client, filters, pages, concurrency)
            stats["pages_probed"] += len(pages)
            for p in pages:
                _, mx = _page_date_bounds(data.get(p, []))
                if mx is not None and mx >= target:
                    return p
            return None

        probes = sorted({lo + int(span * i / width) for i in range(1, width)})
        probes = [p for p in probes if lo <= p <= hi]
        data = _fetch_pages(client, filters, probes, concurrency)
        stats["pages_probed"] += len(probes)

        moved = False
        for p in probes:
            _, mx = _page_date_bounds(data.get(p, []))
            if mx is not None and mx >= target:
                hi = min(hi, p)
                moved = True
            else:
                lo = max(lo, p + 1)
                moved = True
        if not moved:  # pragma: no cover - defensive
            return None
        if lo > hi:
            return None


# --------------------------------------------------------------------------- #
# Window slice fetch (cached)
# --------------------------------------------------------------------------- #
def _run_scan(client: UsaSpendingClient, q: WindowQuery) -> WindowSlice:
    filters = q.filters()
    stats: dict[str, Any] = {
        "universe_total": 0,
        "max_page": 0,
        "first_window_page": None,
        "pages_probed": 0,
        "pages_fetched": 0,
        "pages_in_window": 0,
        "contracts_in_window": 0,
        "truncated": False,
        "window_start": q.window_start.isoformat(),
        "window_end": q.window_end.isoformat(),
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }

    total = client.award_count(filters)
    stats["universe_total"] = total
    if total > MAX_RESULT_LIMIT:
        raise InputError(support_cap_error(total, q.min_award_amount))
    if total <= 0:
        return WindowSlice(query=q, rows=[], stats=stats)

    max_page = math.ceil(total / PAGE_LIMIT)
    stats["max_page"] = max_page

    probe_width = max(2, env_int("PROBE_WIDTH", DEFAULT_PROBE_WIDTH))
    concurrency = max(1, env_int("UPSTREAM_CONCURRENCY", DEFAULT_CONCURRENCY))
    max_window_pages = max(1, env_int("MAX_WINDOW_PAGES", DEFAULT_MAX_WINDOW_PAGES))

    first_page = _find_first_window_page(
        client, filters, max_page, q.window_start, stats, probe_width, concurrency
    )
    if first_page is None:
        return WindowSlice(query=q, rows=[], stats=stats)
    stats["first_window_page"] = first_page

    window_start_iso = q.window_start.isoformat()
    window_end_iso = q.window_end.isoformat()

    rows: list[dict[str, Any]] = []
    page = first_page
    reached_end = False

    while page <= max_page and not reached_end and not stats["truncated"]:
        batch = list(range(page, min(page + concurrency, max_page + 1)))
        remaining = max_window_pages - stats["pages_fetched"]
        if remaining <= 0:
            stats["truncated"] = True
            break
        if len(batch) > remaining:
            batch = batch[:remaining]
            stats["truncated"] = True

        data = _fetch_pages(client, filters, batch, concurrency)
        stats["pages_fetched"] += len(batch)

        for p in batch:
            page_rows = data.get(p, [])
            page_has_window_row = False
            for r in page_rows:
                d = _parse_date(r.get("End Date"))
                if d is not None and q.window_start <= d <= q.window_end:
                    rows.append(r)
                    page_has_window_row = True
            if page_has_window_row:
                stats["pages_in_window"] += 1
            _, mx = _page_date_bounds(page_rows)
            if mx is not None and mx > q.window_end:
                reached_end = True

        page = batch[-1] + 1
        if stats["truncated"]:
            break

    # Dedupe on the unique award key (Award ID alone can repeat across IDVs).
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for r in rows:
        key = str(r.get("generated_internal_id") or r.get("internal_id") or r.get("Award ID") or "")
        if key in seen:
            continue
        seen.add(key)
        deduped.append(r)

    stats["contracts_in_window"] = len(deduped)
    return WindowSlice(query=q, rows=deduped, stats=stats)


def get_window_slice(client: UsaSpendingClient, q: WindowQuery) -> WindowSlice:
    """Return the (cached) contracts expiring inside the query window."""
    key = ("slice",) + q.cache_key()
    cached = _SLICE_CACHE.get(key)
    if cached is not _MISSING:
        rows, stats = cached
        out = WindowSlice(query=q, rows=rows, stats=dict(stats), cache_hit=True)
        return out

    result = _run_scan(client, q)
    ttl = env_float("SLICE_CACHE_TTL_SECONDS", 3600.0)
    if ttl > 0:
        _SLICE_CACHE.set(key, (result.rows, dict(result.stats)), ttl)
    return result
