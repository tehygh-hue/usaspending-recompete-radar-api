"""Regenerate docs/openapi.json and docs/SAMPLE_OUTPUT.md from the live app.

Usage (from the project root):
    python3 scripts/build_docs.py

Runs the full pytest suite (mocked + live smoke), captures the summary line, then records
real request/response pairs for every endpoint (live api.usaspending.gov calls, no API key)
into docs/SAMPLE_OUTPUT.md.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app, clear_all_caches  # noqa: E402

DOCS = ROOT / "docs"


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def _run_pytest() -> str:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--no-header"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    lines = [ln for ln in out.strip().splitlines() if ln.strip()]
    summary = lines[-1] if lines else "(no pytest output)"
    if proc.returncode != 0:
        print(out)
        raise SystemExit(f"pytest failed with exit code {proc.returncode}")
    return summary


def _post(client: TestClient, path: str, body: dict) -> dict:
    r = client.post(path, json=body)
    if r.status_code != 200:
        raise SystemExit(f"live call failed: POST {path} -> {r.status_code} {r.text[:400]}")
    return r.json()


def _without(d: dict, *keys: str) -> dict:
    return {k: v for k, v in d.items() if k not in keys}


def _compact_contract(c: dict) -> dict:
    """Smaller contract view used when embedding grouped responses in the sample doc."""
    keys = [
        "rank",
        "award_id",
        "generated_internal_id",
        "incumbent",
        "awarding_agency",
        "awarding_sub_agency",
        "contract_award_type",
        "naics",
        "psc",
        "award_amount",
        "start_date",
        "end_date",
        "term_days",
        "days_until_expiration",
        "recompete_score",
        "priority",
        "score_breakdown",
        "recommended_action",
        "links",
    ]
    return {k: c[k] for k in keys if k in c}


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    clear_all_caches()
    client = TestClient(app)

    # ---- static OpenAPI (for RapidAPI / API.market / Zyla import)
    spec = client.get("/openapi.json").json()
    (DOCS / "openapi.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---- full pytest (mocked + live)
    pytest_summary = _run_pytest()

    # ---- live request/response pairs (one shared slice: default window, $30M+ universe)
    clear_all_caches()
    health = client.get("/health").json()

    recomp = _post(client, "/v1/recompetes", {"limit": 10})
    pipeline = _post(client, "/v1/agency-pipeline", {"group_by": "subtier", "limit": 8})
    exposure = _post(client, "/v1/incumbent-exposure", {"limit": 8})
    filtered = _post(
        client,
        "/v1/recompetes",
        {"awarding_agency": "Department of Defense", "naics_codes": ["541512"], "limit": 3},
    )

    err_agency = client.post("/v1/recompetes", json={"awarding_agency": "Department of Defnse"}).json()
    err_cap = client.post("/v1/recompetes", json={"min_award_amount": 1_000_000}).json()
    err_window = client.post(
        "/v1/recompetes", json={"window_start_days": 60, "window_end_days": 30}
    ).json()

    s = recomp["summary"]
    md: list[str] = []
    md.append("# SAMPLE_OUTPUT — USAspending Federal Contract Recompete Radar API")
    md.append("")
    md.append(f"- Generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    md.append(
        f"- API version: **{health['version']}** · service: `{health['service']}` · "
        f"window as_of **{recomp['window']['as_of']}** ({recomp['window']['start_date']} → {recomp['window']['end_date']})"
    )
    md.append(f"- pytest result (mock + live): `{pytest_summary}`")
    md.append("")
    md.append(
        "All responses below were produced live: FastAPI `TestClient` → the real public "
        "**api.usaspending.gov** API v2 (no API key). The USAspending award data is revised daily, "
        "so counts, contracts and scores will differ when you re-run."
    )
    md.append("")
    md.append("## 1. GET /health")
    md.append("")
    md.append("```json")
    md.append(_j(health))
    md.append("```")
    md.append("")

    md.append("## 2. POST /v1/recompetes — default window (30–180 days, contracts ≥ $30M)")
    md.append("")
    md.append("```bash")
    md.append('curl -X POST "$BASE_URL/v1/recompetes" -H "Content-Type: application/json" \\')
    md.append('  -d \'{"limit": 10}\'')
    md.append("```")
    md.append("")
    md.append(
        f"Window summary: **{s['contracts_in_window']:,} contracts** expiring inside the window · total value "
        f"**${s['total_expiring_value']:,.0f}** · median award **${s['median_award_amount']:,.0f}** · "
        f"**{s['incumbents']:,} incumbents** · **{s['agencies']} agencies** · avg score **{s['avg_recompete_score']}** · "
        f"by priority `{_j(s['by_priority'])}`"
    )
    md.append("")
    md.append(
        f"Scan telemetry: universe **{recomp['scan']['universe_total']:,}** contracts "
        f"(max page {recomp['scan']['universe_max_page']}) · first window page **{recomp['scan']['first_window_page']}** · "
        f"pages probed **{recomp['scan']['pages_probed']}** · pages fetched **{recomp['scan']['pages_fetched']}** · "
        f"truncated **{recomp['scan']['truncated']}** · slice cache hit **{recomp['scan']['slice_cache_hit']}**"
    )
    md.append("")
    md.append("Top 10 ranked leads (as returned):")
    md.append("")
    md.append("| # | recompete_score | priority | award_id | incumbent | agency (sub) | award_amount | end_date | days left |")
    md.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for c in recomp["recompetes"]:
        md.append(
            f"| {c['rank']} | {c['recompete_score']} | {c['priority']} | `{c['award_id']}` | "
            f"{c['incumbent']} | {c['awarding_sub_agency']} | ${c['award_amount']:,.0f} | {c['end_date']} | "
            f"{c['days_until_expiration']} |"
        )
    md.append("")
    md.append("Full response for the top 3 leads (the API returns all `limit` leads with the same shape;")
    md.append("`window`, `summary`, `scan`, `scoring_model`, `data_source`, `disclaimer` are shown in full):")
    md.append("")
    view = dict(recomp)
    view["recompetes"] = [dict(c, **{"score_breakdown": c["score_breakdown"]}) for c in recomp["recompetes"][:2]]
    md.append("```json")
    md.append(_j(view))
    md.append("```")
    md.append("")

    md.append("## 3. POST /v1/agency-pipeline — expiring value by awarding sub-agency (`group_by=subtier`)")
    md.append("")
    md.append("```bash")
    md.append('curl -X POST "$BASE_URL/v1/agency-pipeline" -H "Content-Type: application/json" \\')
    md.append('  -d \'{"group_by": "subtier", "limit": 8}\'')
    md.append("```")
    md.append("")
    md.append(
        f"Same window slice → `slice_cache_hit` **{pipeline['scan']['slice_cache_hit']}** · "
        f"groups in window **{pipeline['summary']['groups_in_window']}**"
    )
    md.append("")
    md.append("| # | sub-agency | contracts | total expiring value | share | avg score | ENGAGE_NOW |")
    md.append("| --- | --- | --- | --- | --- | --- | --- |")
    for g in pipeline["pipeline"]:
        md.append(
            f"| {g['rank']} | {g['agency_name']} | {g['expiring_contracts']} | "
            f"${g['total_expiring_value']:,.0f} | {g['share_of_window_value']:.1%} | "
            f"{g['avg_recompete_score']} | {g['by_priority']['ENGAGE_NOW']} |"
        )
    md.append("")
    view3 = dict(pipeline)
    view3["pipeline"] = pipeline["pipeline"][:2]
    md.append("```json")
    md.append(_j(view3))
    md.append("```")
    md.append("")

    md.append("## 4. POST /v1/incumbent-exposure — incumbents holding the most value expiring inside the window")
    md.append("")
    md.append("```bash")
    md.append('curl -X POST "$BASE_URL/v1/incumbent-exposure" -H "Content-Type: application/json" \\')
    md.append('  -d \'{"limit": 8}\'')
    md.append("```")
    md.append("")
    md.append(
        f"Same window slice → `slice_cache_hit` **{exposure['scan']['slice_cache_hit']}** · "
        f"incumbents in window **{exposure['summary']['incumbents_in_window']:,}** · "
        f"total exposure value **${exposure['summary']['total_exposure_value']:,.0f}**"
    )
    md.append("")
    md.append("| # | incumbent | contracts | exposure value | band | max score | top agency |")
    md.append("| --- | --- | --- | --- | --- | --- | --- |")
    for g in exposure["incumbents"]:
        top_agency = g["top_agencies"][0]["agency_name"] if g.get("top_agencies") else "—"
        md.append(
            f"| {g['rank']} | {g['incumbent']} | {g['expiring_contracts']} | ${g['exposure_value']:,.0f} | "
            f"{g['exposure_band']} | {g['max_recompete_score']} | {top_agency} |"
        )
    md.append("")
    view4 = dict(exposure)
    view4["incumbents"] = exposure["incumbents"][:2]
    md.append("```json")
    md.append(_j(view4))
    md.append("```")
    md.append("")

    md.append("## 5. POST /v1/recompetes — filtered: `awarding_agency=Department of Defense`, `naics_codes=[541512]`")
    md.append("")
    md.append("```bash")
    md.append('curl -X POST "$BASE_URL/v1/recompetes" -H "Content-Type: application/json" \\')
    md.append('  -d \'{"awarding_agency": "Department of Defense", "naics_codes": ["541512"], "limit": 3}\'')
    md.append("```")
    md.append("")
    fs = filtered["summary"]
    md.append(
        f"Universe **{filtered['scan']['universe_total']:,}** contracts (agency + NAICS filter applied upstream) → "
        f"**{fs['contracts_in_window']:,}** in window · total value ${fs['total_expiring_value']:,.0f} · "
        f"avg score **{fs['avg_recompete_score']}** · by priority `{_j(fs['by_priority'])}`"
    )
    md.append("")
    md.append("```json")
    md.append(_j(filtered))
    md.append("```")
    md.append("")

    md.append("## 6. Error responses")
    md.append("")
    md.append("`POST /v1/recompetes` with an unknown agency → HTTP 422 (with a did-you-mean hint):")
    md.append("")
    md.append("```json")
    md.append(_j(err_agency))
    md.append("```")
    md.append("")
    md.append("`POST /v1/recompetes` with `min_award_amount: 1000000` (universe above the 50,000-result cap) → HTTP 422:")
    md.append("")
    md.append("```json")
    md.append(_j(err_cap))
    md.append("```")
    md.append("")
    md.append("`POST /v1/recompetes` with `window_end_days <= window_start_days` → HTTP 422:")
    md.append("")
    md.append("```json")
    md.append(_j(err_window))
    md.append("```")
    md.append("")
    md.append(
        "Validation failures return HTTP **422** (`detail` string or Pydantic error list); when "
        "`RAPIDAPI_PROXY_SECRET` is configured, a missing/invalid `X-RapidAPI-Proxy-Secret` returns **401**; "
        "if the USAspending API fails (5xx / network / persistent 403), the API returns **503**."
    )
    md.append("")

    md.append("## 7. Scoring model (v1.0) — also returned as `scoring_model` in every response")
    md.append("")
    md.append("```")
    md.append("recompete_score = value_points + timing_points + term_points + award_type_points   (0–100)")
    md.append("")
    md.append("value_points       0–40   40 * clamp(log10(award_amount / 1,000,000) / 3, 0, 1)   ($1M→0, $30M→19.7, $100M→26.7, $1B→40)")
    md.append("timing_points      0–30   days<=30:10 · 30–60: linear 10→30 · 60–120: 30 (sweet spot) · 120–180: linear 30→12 ·")
    md.append("                          180–365: linear 12→5 · 365–730: linear 5→0")
    md.append("term_points        0–15   15 * clamp(term_days / 1826, 0, 1)                       (1y→3.0, 3y→9.0, 5y+→15)")
    md.append("award_type_points  0–15   DEFINITIVE CONTRACT 15 · DELIVERY ORDER 11 · BPA CALL 8 · PURCHASE ORDER 5 · other 7")
    md.append("")
    md.append("priority:  ENGAGE_NOW >= 80   ·   TRACK 65–79.9   ·   PIPELINE < 65")
    md.append("exposure_band (incumbent-exposure):  CRITICAL >= $1B · HIGH >= $250M · MEDIUM >= $50M · LOW < $50M")
    md.append("```")
    md.append("")
    md.append("## 8. Reproduce")
    md.append("")
    md.append("```bash")
    md.append("cd monetization_2500/rapidapi-05-usaspending-recompete")
    md.append("python3 -m pytest -q                  # mocked + live smoke")
    md.append("python3 -m pytest -q -m 'not live'    # mocked only (offline)")
    md.append("uvicorn app.main:app --reload --port 8000")
    md.append("curl -s http://127.0.0.1:8000/health")
    md.append("curl -s -X POST http://127.0.0.1:8000/v1/recompetes \\")
    md.append("  -H 'Content-Type: application/json' -d '{\"limit\": 10}'")
    md.append("python3 scripts/build_docs.py         # regenerate docs/openapi.json + docs/SAMPLE_OUTPUT.md")
    md.append("```")
    md.append("")

    (DOCS / "SAMPLE_OUTPUT.md").write_text("\n".join(md), encoding="utf-8")
    print("wrote docs/openapi.json and docs/SAMPLE_OUTPUT.md")
    print("pytest:", pytest_summary)
    print(
        "live summary:",
        {
            "contracts_in_window": s["contracts_in_window"],
            "total_expiring_value": s["total_expiring_value"],
            "universe_total": recomp["scan"]["universe_total"],
            "pages_fetched": recomp["scan"]["pages_fetched"],
            "top_score": recomp["recompetes"][0]["recompete_score"],
            "top_award": recomp["recompetes"][0]["award_id"],
            "pipeline_groups": pipeline["summary"]["groups_in_window"],
            "incumbents": exposure["summary"]["incumbents_in_window"],
        },
    )


if __name__ == "__main__":
    main()
