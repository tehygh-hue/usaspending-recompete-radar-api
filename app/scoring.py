"""Recompete scoring, action recommendations and aggregations.

Everything here is deterministic and auditable: given a USAspending contract row and the
``as_of`` date, ``recompete_score`` (0–100) is the sum of four transparent components.

    recompete_score = value_points + timing_points + term_points + award_type_points

    value_points       0–40  40 * clamp(log10(award_amount / $1M) / 3, 0, 1)   ($1M → 0, $1B → 40)
    timing_points      0–30  proximity to the 60–120 day recompete sweet spot (see timing_points())
    term_points        0–15  15 * clamp(term_days / 1826, 0, 1)               (5-year term → 15)
    award_type_points  0–15  DEFINITIVE CONTRACT 15 · DELIVERY ORDER 11 · BPA CALL 8 ·
                              PURCHASE ORDER 5 · other 7

Priority bands (action recommendation):
    ENGAGE_NOW  score >= 80
    TRACK       65 <= score < 80
    PIPELINE    score < 65
"""

from __future__ import annotations

import difflib
import math
from collections import defaultdict
from datetime import date
from typing import Any

# --------------------------------------------------------------------------- #
# Scoring model constants (v1.0)
# --------------------------------------------------------------------------- #
VALUE_POINTS_MAX = 40.0
VALUE_FLOOR_USD = 1_000_000.0  # $1M → 0 points
VALUE_CEIL_USD = 1_000_000_000.0  # $1B → 40 points (3 decades)

TIMING_POINTS_MAX = 30.0
TIMING_SWEET_SPOT_DAYS = (60, 120)

TERM_POINTS_MAX = 15.0
TERM_FULL_DAYS = 1826.0  # 5 years

AWARD_TYPE_POINTS: dict[str, float] = {
    "DEFINITIVE CONTRACT": 15.0,
    "DELIVERY ORDER": 11.0,
    "BPA CALL": 8.0,
    "PURCHASE ORDER": 5.0,
}
AWARD_TYPE_DEFAULT_POINTS = 7.0

PRIORITY_ENGAGE_NOW = "ENGAGE_NOW"
PRIORITY_TRACK = "TRACK"
PRIORITY_PIPELINE = "PIPELINE"

ENGAGE_NOW_THRESHOLD = 80.0
TRACK_THRESHOLD = 65.0

# Upper bound of a value when the filter universe has to stay under the 50,000-row cap.
DEFAULT_MIN_AWARD_AMOUNT = 30_000_000.0

EXPOSURE_BANDS = [
    (1_000_000_000.0, "CRITICAL"),
    (250_000_000.0, "HIGH"),
    (50_000_000.0, "MEDIUM"),
]

DESCRIPTION_LIMIT = 400

SCORING_MODEL: dict[str, Any] = {
    "version": "1.0",
    "formula": "recompete_score = value_points + timing_points + term_points + award_type_points (0-100)",
    "value_points": {
        "max": VALUE_POINTS_MAX,
        "formula": "40 * clamp(log10(award_amount / 1000000) / 3, 0, 1)",
        "anchors": {"$1M": 0, "$30M": 19.7, "$100M": 26.7, "$1B": 40},
    },
    "timing_points": {
        "max": TIMING_POINTS_MAX,
        "sweet_spot_days": list(TIMING_SWEET_SPOT_DAYS),
        "curve": (
            "days<=30: 10 · 30-60: linear 10→30 · 60-120: 30 · 120-180: linear 30→12 · "
            "180-365: linear 12→5 · >365: linear 5→0 at 730"
        ),
    },
    "term_points": {
        "max": TERM_POINTS_MAX,
        "formula": "15 * clamp(term_days / 1826, 0, 1)",
        "anchors": {"1 year": 3.0, "3 years": 9.0, "5+ years": 15.0},
    },
    "award_type_points": {**AWARD_TYPE_POINTS, "other": AWARD_TYPE_DEFAULT_POINTS},
    "priority_bands": {
        PRIORITY_ENGAGE_NOW: f"{ENGAGE_NOW_THRESHOLD:.0f}-100",
        PRIORITY_TRACK: f"{TRACK_THRESHOLD:.0f}-{ENGAGE_NOW_THRESHOLD - 0.1:.1f}",
        PRIORITY_PIPELINE: f"0-{TRACK_THRESHOLD - 0.1:.1f}",
    },
    "exposure_bands": {
        "CRITICAL": ">= $1,000,000,000",
        "HIGH": ">= $250,000,000",
        "MEDIUM": ">= $50,000,000",
        "LOW": "< $50,000,000",
    },
    "default_min_award_amount": DEFAULT_MIN_AWARD_AMOUNT,
}

PRIORITY_ACTIONS: dict[str, dict[str, Any]] = {
    PRIORITY_ENGAGE_NOW: {
        "priority": "P1",
        "timeframe_days": 14,
        "summary": (
            "High-value contract expiring inside the recompete sweet spot. Open the capture now: "
            "identify the requiring activity's contracting office and the incumbent's re-bid position."
        ),
    },
    PRIORITY_TRACK: {
        "priority": "P2",
        "timeframe_days": 30,
        "summary": (
            "Medium priority. Put the contract on the recompete watchlist, start qualification "
            "research and re-score as the expiration approaches."
        ),
    },
    PRIORITY_PIPELINE: {
        "priority": "P3",
        "timeframe_days": 90,
        "summary": (
            "Long-range pipeline lead. Log it and revisit when the contract enters the "
            "180-day recompete window."
        ),
    },
}


class InputError(ValueError):
    """The caller supplied an invalid or unsupported query."""


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def parse_date(value: Any) -> date | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def days_until(expiration: date, as_of: date) -> int:
    return (expiration - as_of).days


def clean_description(text: Any, limit: int = DESCRIPTION_LIMIT) -> tuple[str | None, bool]:
    """Whitespace-normalize a USAspending description; trim raw FPDS records and long text."""
    if not isinstance(text, str):
        return None, False
    t = " ".join(text.split())
    if not t:
        return None, False
    # Old records carry the raw pipe-delimited FPDS transaction string — not human readable.
    if len(t) > 20 and t[:6].isdigit() and t[6:7] == "!" and t.count("!") >= 6:
        return None, True
    if len(t) > limit:
        return t[: limit - 1].rstrip() + "…", True
    return t, False


# --------------------------------------------------------------------------- #
# Score components
# --------------------------------------------------------------------------- #
def value_points(award_amount: float | None) -> float:
    if not award_amount or award_amount <= 0:
        return 0.0
    ratio = math.log10(award_amount / VALUE_FLOOR_USD) / math.log10(VALUE_CEIL_USD / VALUE_FLOOR_USD)
    return round(VALUE_POINTS_MAX * min(1.0, max(0.0, ratio)), 1)


def timing_points(days_until_expiration: float) -> float:
    """Proximity to the 60–120 day recompete sweet spot (0–30)."""
    d = float(days_until_expiration)
    if d <= 30:
        pts = 10.0
    elif d <= 60:
        pts = 10.0 + 20.0 * (d - 30.0) / 30.0
    elif d <= 120:
        pts = TIMING_POINTS_MAX
    elif d <= 180:
        pts = 30.0 - 18.0 * (d - 120.0) / 60.0
    elif d <= 365:
        pts = max(0.0, 12.0 - 7.0 * (d - 180.0) / 185.0)
    elif d <= 730:
        pts = max(0.0, 5.0 - 5.0 * (d - 365.0) / 365.0)
    else:
        pts = 0.0
    return round(pts, 1)


def term_points(term_days: int | None) -> float:
    if term_days is None or term_days <= 0:
        return 0.0
    return round(TERM_POINTS_MAX * min(1.0, term_days / TERM_FULL_DAYS), 1)


def award_type_points(contract_award_type: Any) -> float:
    key = str(contract_award_type or "").strip().upper()
    return AWARD_TYPE_POINTS.get(key, AWARD_TYPE_DEFAULT_POINTS)


def priority_for_score(score: float) -> str:
    if score >= ENGAGE_NOW_THRESHOLD:
        return PRIORITY_ENGAGE_NOW
    if score >= TRACK_THRESHOLD:
        return PRIORITY_TRACK
    return PRIORITY_PIPELINE


def exposure_band(exposure_value: float) -> str:
    for threshold, band in EXPOSURE_BANDS:
        if exposure_value >= threshold:
            return band
    return "LOW"


# --------------------------------------------------------------------------- #
# Contract scoring
# --------------------------------------------------------------------------- #
def usaspending_url(generated_internal_id: str | None) -> str | None:
    if not generated_internal_id:
        return None
    return f"https://www.usaspending.gov/award/{generated_internal_id}"


def _agency_field(row: dict[str, Any], key: str) -> str | None:
    v = row.get(key)
    return str(v) if isinstance(v, str) and v.strip() else None


def _naics(row: dict[str, Any]) -> dict[str, Any] | None:
    naics = row.get("NAICS")
    if isinstance(naics, dict) and naics.get("code"):
        return {"code": str(naics.get("code")), "description": naics.get("description")}
    code = row.get("naics_code")
    if code:
        return {"code": str(code), "description": None}
    return None


def _psc(row: dict[str, Any]) -> dict[str, Any] | None:
    psc = row.get("PSC")
    if isinstance(psc, dict) and psc.get("code"):
        return {"code": str(psc.get("code")), "description": psc.get("description")}
    code = row.get("psc_code")
    if code:
        return {"code": str(code), "description": None}
    return None


def _recommended_action(priority: str, ctx: dict[str, Any]) -> dict[str, Any]:
    base = PRIORITY_ACTIONS[priority]
    award_id = ctx.get("award_id") or "this award"
    end_date = ctx.get("end_date") or "the contract end date"
    days = ctx.get("days_until_expiration")
    sub_agency = ctx.get("awarding_sub_agency") or ctx.get("awarding_agency") or "the contracting office"
    url = ctx.get("usaspending_url") or "https://www.usaspending.gov"

    if priority == PRIORITY_ENGAGE_NOW:
        steps = [
            f"Open the award on USAspending ({url}) and confirm the scope ({ctx.get('naics_description') or 'see PSC/NAICS'}).",
            f"Contact the contracting office at {sub_agency} for the recompete acquisition plan and market-research notice.",
            "Watch SAM.gov / FPDS for a presolicitation notice and map the incumbent's teaming partners.",
            "Run a bid/no-bid review within 14 days and assign a capture owner.",
        ]
    elif priority == PRIORITY_TRACK:
        steps = [
            f"Add {award_id} to the recompete watchlist (ends {end_date}, {days} days out).",
            "Check SAM.gov for a follow-on solicitation or a bridge contract on this requirement.",
            "Re-run POST /v1/recompetes in 30 days as the expiration approaches.",
        ]
    else:
        steps = [
            f"Log {award_id} in the long-range pipeline (ends {end_date}, {days} days out).",
            "Revisit when the contract enters the 180-day recompete window.",
        ]

    return {
        "code": priority,
        "priority": base["priority"],
        "timeframe_days": base["timeframe_days"],
        "summary": base["summary"],
        "steps": steps,
    }


def score_contract(row: dict[str, Any], as_of: date) -> dict[str, Any]:
    """Turn one USAspending contract row into a scored, actionable recompete lead."""
    end = parse_date(row.get("End Date"))
    start = parse_date(row.get("Start Date"))
    amount = float(row.get("Award Amount") or 0.0)

    dte: int | None = days_until(end, as_of) if end else None
    term_days: int | None = (end - start).days if (start and end) else None

    vp = value_points(amount)
    tp = timing_points(dte) if dte is not None else 0.0
    termp = term_points(term_days)
    typep = award_type_points(row.get("Contract Award Type"))
    raw_total = round(vp + tp + termp + typep, 1)
    score = round(min(100.0, max(0.0, raw_total)), 1)
    priority = priority_for_score(score)

    description, desc_truncated = clean_description(row.get("Description"))
    naics = _naics(row)
    psc = _psc(row)
    gen_id = row.get("generated_internal_id")
    award_id = row.get("Award ID")

    contract = {
        "award_id": award_id,
        "generated_internal_id": gen_id,
        "incumbent": row.get("Recipient Name"),
        "awarding_agency": _agency_field(row, "Awarding Agency"),
        "awarding_sub_agency": _agency_field(row, "Awarding Sub Agency"),
        "agency_slug": row.get("agency_slug"),
        "contract_award_type": row.get("Contract Award Type"),
        "naics": naics,
        "psc": psc,
        "description": description,
        "description_truncated": desc_truncated,
        "award_amount": amount,
        "start_date": start.isoformat() if start else None,
        "end_date": end.isoformat() if end else None,
        "term_days": term_days,
        "days_until_expiration": dte,
        "recompete_score": score,
        "priority": priority,
        "score_breakdown": {
            "value_points": vp,
            "timing_points": tp,
            "term_points": termp,
            "award_type_points": typep,
            "raw_total": raw_total,
            "recompete_score": score,
            "inputs": {
                "award_amount": amount,
                "days_until_expiration": dte,
                "term_days": term_days,
                "contract_award_type": row.get("Contract Award Type"),
            },
            "formula": "value_points + timing_points + term_points + award_type_points",
        },
        "recommended_action": _recommended_action(
            priority,
            {
                "award_id": award_id,
                "end_date": end.isoformat() if end else None,
                "days_until_expiration": dte,
                "awarding_sub_agency": _agency_field(row, "Awarding Sub Agency"),
                "awarding_agency": _agency_field(row, "Awarding Agency"),
                "naics_description": naics.get("description") if naics else None,
                "usaspending_url": usaspending_url(gen_id),
            },
        ),
        "links": {
            "usaspending": usaspending_url(gen_id),
        },
    }
    return contract


def score_contracts(rows: list[dict[str, Any]], as_of: date) -> list[dict[str, Any]]:
    return [score_contract(r, as_of) for r in rows]


def sort_contracts(scored: list[dict[str, Any]], sort_by: str) -> list[dict[str, Any]]:
    if sort_by == "award_amount":
        return sorted(scored, key=lambda c: (-(c.get("award_amount") or 0.0), c.get("award_id") or ""))
    if sort_by == "days_until_expiration":
        return sorted(
            scored,
            key=lambda c: (c.get("days_until_expiration") if c.get("days_until_expiration") is not None else 10**9,
                           -(c.get("recompete_score") or 0.0)),
        )
    # default: recompete_score desc, then award amount desc
    return sorted(
        scored,
        key=lambda c: (-(c.get("recompete_score") or 0.0), -(c.get("award_amount") or 0.0), c.get("award_id") or ""),
    )


def compact_contract(c: dict[str, Any]) -> dict[str, Any]:
    """Small contract card used inside grouped responses."""
    return {
        "award_id": c.get("award_id"),
        "generated_internal_id": c.get("generated_internal_id"),
        "incumbent": c.get("incumbent"),
        "awarding_agency": c.get("awarding_agency"),
        "awarding_sub_agency": c.get("awarding_sub_agency"),
        "award_amount": c.get("award_amount"),
        "end_date": c.get("end_date"),
        "days_until_expiration": c.get("days_until_expiration"),
        "recompete_score": c.get("recompete_score"),
        "priority": c.get("priority"),
        "usaspending_url": (c.get("links") or {}).get("usaspending"),
    }


def _priority_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    counts = {PRIORITY_ENGAGE_NOW: 0, PRIORITY_TRACK: 0, PRIORITY_PIPELINE: 0}
    for c in items:
        p = c.get("priority")
        if p in counts:
            counts[p] += 1
    return counts


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    s = sorted(values)
    n = len(s)
    mid = n // 2
    if n % 2:
        return round(s[mid], 2)
    return round((s[mid - 1] + s[mid]) / 2.0, 2)


# --------------------------------------------------------------------------- #
# /v1/recompetes — ranked recompete leads + window summary
# --------------------------------------------------------------------------- #
def build_recompetes(
    scored: list[dict[str, Any]],
    *,
    limit: int,
    sort_by: str,
    include_breakdown: bool,
) -> dict[str, Any]:
    ordered = sort_contracts(scored, sort_by)
    top = ordered[:limit]

    out_contracts: list[dict[str, Any]] = []
    for i, c in enumerate(top, start=1):
        item = dict(c)
        item["rank"] = i
        if not include_breakdown:
            item.pop("score_breakdown", None)
        out_contracts.append(item)

    scores = [c.get("recompete_score") or 0.0 for c in scored]
    amounts = [c.get("award_amount") or 0.0 for c in scored]
    summary = {
        "contracts_in_window": len(scored),
        "total_expiring_value": round(sum(amounts), 2),
        "median_award_amount": _median(amounts),
        "incumbents": len({c.get("incumbent") for c in scored if c.get("incumbent")}),
        "agencies": len({c.get("awarding_agency") for c in scored if c.get("awarding_agency")}),
        "by_priority": _priority_counts(scored),
        "avg_recompete_score": round(sum(scores) / len(scores), 1) if scores else None,
        "max_recompete_score": max(scores) if scores else None,
        "returned": len(out_contracts),
        "sort_by": sort_by,
    }
    return {"summary": summary, "recompetes": out_contracts}


# --------------------------------------------------------------------------- #
# /v1/agency-pipeline — expiring value grouped by awarding agency / sub-agency
# --------------------------------------------------------------------------- #
def build_agency_pipeline(
    scored: list[dict[str, Any]],
    *,
    group_by: str,
    limit: int,
    include_top_contracts: bool,
    top_contracts_per_group: int = 3,
) -> dict[str, Any]:
    key_field = "awarding_sub_agency" if group_by == "subtier" else "awarding_agency"
    total_value = sum(c.get("award_amount") or 0.0 for c in scored)

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in scored:
        name = c.get(key_field) or "Unknown"
        groups[name].append(c)

    pipeline: list[dict[str, Any]] = []
    for name, items in groups.items():
        value = sum(c.get("award_amount") or 0.0 for c in items)
        scores = [c.get("recompete_score") or 0.0 for c in items]
        top = sort_contracts(items, "recompete_score")[:top_contracts_per_group]
        pipeline.append(
            {
                "agency_name": name,
                "agency_slug": next((c.get("agency_slug") for c in items if c.get("agency_slug")), None)
                if group_by == "toptier"
                else None,
                "expiring_contracts": len(items),
                "total_expiring_value": round(value, 2),
                "share_of_window_value": round(value / total_value, 4) if total_value else 0.0,
                "avg_recompete_score": round(sum(scores) / len(scores), 1) if scores else None,
                "max_recompete_score": max(scores) if scores else None,
                "by_priority": _priority_counts(items),
                "top_contracts": [compact_contract(c) for c in top] if include_top_contracts else [],
            }
        )

    pipeline.sort(key=lambda g: (-g["total_expiring_value"], g["agency_name"]))
    total_groups = len(pipeline)
    for i, g in enumerate(pipeline, start=1):
        g["rank"] = i
    pipeline = pipeline[:limit]

    return {
        "group_by": group_by,
        "pipeline": pipeline,
        "summary": {
            "groups_in_window": total_groups,
            "returned": len(pipeline),
            "contracts_in_window": len(scored),
            "total_expiring_value": round(total_value, 2),
            "top_group": (
                {
                    "agency_name": pipeline[0]["agency_name"],
                    "total_expiring_value": pipeline[0]["total_expiring_value"],
                    "expiring_contracts": pipeline[0]["expiring_contracts"],
                }
                if pipeline
                else None
            ),
        },
    }


# --------------------------------------------------------------------------- #
# /v1/incumbent-exposure — which incumbents hold the most value expiring soon
# --------------------------------------------------------------------------- #
def build_incumbent_exposure(
    scored: list[dict[str, Any]],
    *,
    limit: int,
    min_exposure_amount: float | None,
    recipient_contains: str | None,
    include_top_contracts: bool,
    top_contracts_per_incumbent: int = 3,
) -> dict[str, Any]:
    total_value = sum(c.get("award_amount") or 0.0 for c in scored)

    needle = (recipient_contains or "").strip().lower()
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in scored:
        name = c.get("incumbent") or "Unknown"
        if needle and needle not in name.lower():
            continue
        groups[name].append(c)

    incumbents: list[dict[str, Any]] = []
    for name, items in groups.items():
        value = sum(c.get("award_amount") or 0.0 for c in items)
        if min_exposure_amount is not None and value < min_exposure_amount:
            continue
        scores = [c.get("recompete_score") or 0.0 for c in items]
        top = sort_contracts(items, "recompete_score")[:top_contracts_per_incumbent]

        agency_values: dict[str, float] = defaultdict(float)
        for c in items:
            agency_values[c.get("awarding_agency") or "Unknown"] += c.get("award_amount") or 0.0
        agencies = [
            {"agency_name": a, "exposure_value": round(v, 2)}
            for a, v in sorted(agency_values.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        ]

        incumbents.append(
            {
                "incumbent": name,
                "expiring_contracts": len(items),
                "exposure_value": round(value, 2),
                "share_of_window_value": round(value / total_value, 4) if total_value else 0.0,
                "exposure_band": exposure_band(value),
                "avg_recompete_score": round(sum(scores) / len(scores), 1) if scores else None,
                "max_recompete_score": max(scores) if scores else None,
                "by_priority": _priority_counts(items),
                "top_agencies": agencies,
                "top_contracts": [compact_contract(c) for c in top] if include_top_contracts else [],
            }
        )

    incumbents.sort(key=lambda g: (-g["exposure_value"], g["incumbent"]))
    total_incumbents = len(incumbents)
    for i, g in enumerate(incumbents, start=1):
        g["rank"] = i
    incumbents = incumbents[:limit]

    return {
        "incumbents": incumbents,
        "summary": {
            "incumbents_in_window": total_incumbents,
            "returned": len(incumbents),
            "contracts_in_window": len(scored),
            "total_exposure_value": round(total_value, 2),
            "top_incumbent": (
                {
                    "incumbent": incumbents[0]["incumbent"],
                    "exposure_value": incumbents[0]["exposure_value"],
                    "expiring_contracts": incumbents[0]["expiring_contracts"],
                    "exposure_band": incumbents[0]["exposure_band"],
                }
                if incumbents
                else None
            ),
        },
    }


# --------------------------------------------------------------------------- #
# Agency name resolution (awarding_agency filter)
# --------------------------------------------------------------------------- #
def resolve_agency_name(agencies: list[dict[str, Any]], query: str) -> str:
    """Match a user-supplied agency name / abbreviation / slug to a canonical toptier name."""
    q = str(query or "").strip().lower()
    if not q:
        raise InputError("awarding_agency must not be blank.")
    for a in agencies:
        candidates = {
            str(a.get("agency_name") or "").strip().lower(),
            str(a.get("abbreviation") or "").strip().lower(),
            str(a.get("agency_slug") or "").strip().lower(),
        }
        if q in candidates:
            return str(a["agency_name"])

    names = [str(a.get("agency_name")) for a in agencies if a.get("agency_name")]
    close = difflib.get_close_matches(query, names, n=3, cutoff=0.45)
    hint = f" Did you mean: {', '.join(close)}?" if close else ""
    raise InputError(
        f"Unknown awarding_agency '{query}'. Use a USAspending toptier agency name "
        f"(e.g. 'Department of Defense'), its abbreviation (e.g. 'DOD') or its slug.{hint}"
    )
