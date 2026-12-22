"""pytest suite for the USAspending Federal Contract Recompete Radar API.

- Unit tests: score components (value / timing / term / award type), priorities, exposure
  bands, description cleaning, agency resolution, sorting and the top-level score math.
- Integration tests: FastAPI endpoints with the USAspending API v2 mocked through
  ``httpx.MockTransport`` over a deterministic synthetic contract dataset (sorted by
  "End Date", page-based like the real award search).
- Live smoke tests (``@pytest.mark.live``): hit the real api.usaspending.gov through the
  running app. Deselect with ``-m "not live"``.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app, clear_all_caches, get_source_client
from app.radar import WindowQuery, _page_date_bounds, _parse_date, today_utc
from app.scoring import (
    AWARD_TYPE_POINTS,
    DEFAULT_MIN_AWARD_AMOUNT,
    ENGAGE_NOW_THRESHOLD,
    PRIORITY_ENGAGE_NOW,
    PRIORITY_PIPELINE,
    PRIORITY_TRACK,
    TRACK_THRESHOLD,
    award_type_points,
    build_agency_pipeline,
    build_incumbent_exposure,
    build_recompetes,
    clean_description,
    exposure_band,
    priority_for_score,
    resolve_agency_name,
    score_contract,
    score_contracts,
    sort_contracts,
    term_points,
    timing_points,
    value_points,
)
from app.scoring import InputError
from app.sources import MAX_RESULT_LIMIT, PAGE_LIMIT, UsaSpendingClient, support_cap_error

FIXTURES = Path(__file__).parent / "fixtures"

REAL_SAMPLE = json.loads((FIXTURES / "real_window_sample.json").read_text(encoding="utf-8"))
AGENCIES = json.loads((FIXTURES / "toptier_agencies.json").read_text(encoding="utf-8"))

AS_OF = today_utc()

# --------------------------------------------------------------------------- #
# Deterministic synthetic USAspending dataset (sorted by "End Date")
# --------------------------------------------------------------------------- #
AGENCY_SUB = {
    "Department of Defense": [
        "Department of the Army",
        "Department of the Navy",
        "Department of the Air Force",
    ],
    "Department of Health and Human Services": [
        "Centers for Medicare and Medicaid Services",
        "National Institutes of Health",
    ],
    "Department of Veterans Affairs": ["Department of Veterans Affairs"],
    "General Services Administration": ["Federal Acquisition Service"],
}
AGENCY_SLUG = {
    "Department of Defense": "department-of-defense",
    "Department of Health and Human Services": "department-of-health-and-human-services",
    "Department of Veterans Affairs": "department-of-veterans-affairs",
    "General Services Administration": "general-services-administration",
}
AGENCY_CYCLE = list(AGENCY_SUB.keys())
NAICS_CYCLE = [
    ("541512", "COMPUTER SYSTEMS DESIGN SERVICES"),
    ("541330", "ENGINEERING SERVICES"),
    ("541715", "R&D IN PHYSICAL, ENGINEERING AND LIFE SCIENCES"),
    ("236220", "COMMERCIAL AND INSTITUTIONAL BUILDING CONSTRUCTION"),
]
PSC_CYCLE = [
    ("D310", "IT AND TELECOM - CYBER SECURITY"),
    ("R425", "ENGINEERING AND TECHNICAL SERVICES"),
    ("Y1BG", "CONSTRUCTION OF ELECTRONIC AND COMMUNICATIONS FACILITIES"),
    ("R414", "SYSTEMS ENGINEERING SERVICES"),
]
TYPE_CYCLE = ["DEFINITIVE CONTRACT", "DELIVERY ORDER", "BPA CALL", "PURCHASE ORDER"]


def make_dataset(as_of: date, n: int = 1500) -> list[dict[str, Any]]:
    """n synthetic contracts, one per day from as_of-120d to as_of+(n-121)d, End Date ascending."""
    rows: list[dict[str, Any]] = []
    for i in range(n):
        days = -120 + i
        end = as_of + timedelta(days=days)
        term_years = 1 + (i % 5)
        start = end - timedelta(days=365 * term_years + (i % 30))
        amount = round(30_000_000 + ((i * 37) % 100) * 9_000_000 + (i % 7) * 333_333.33, 2)
        agency = AGENCY_CYCLE[i % len(AGENCY_CYCLE)]
        subs = AGENCY_SUB[agency]
        sub = subs[i % len(subs)]
        naics = NAICS_CYCLE[i % len(NAICS_CYCLE)]
        psc = PSC_CYCLE[i % len(PSC_CYCLE)]
        rows.append(
            {
                "internal_id": 1_000_000 + i,
                "Award ID": f"AWD{i:06d}",
                "Recipient Name": f"INCUMBENT {i % 23:02d} CORP",
                "Start Date": start.isoformat(),
                "End Date": end.isoformat(),
                "Award Amount": amount,
                "Awarding Agency": agency,
                "Awarding Sub Agency": sub,
                "Description": f"Requirement {i} — {naics[1].lower()} support services",
                "generated_internal_id": f"CONT_AWD_AWD{i:06d}_{i % 4}_9700",
                "NAICS": {"code": naics[0], "description": naics[1]},
                "PSC": {"code": psc[0], "description": psc[1]},
                "Contract Award Type": TYPE_CYCLE[i % len(TYPE_CYCLE)],
                "naics_code": naics[0],
                "psc_code": psc[0],
                "agency_slug": AGENCY_SLUG[agency],
            }
        )
    return rows


DATASET = make_dataset(AS_OF)


def expected_window_rows(rows: list[dict[str, Any]], start_days: int, end_days: int) -> list[dict[str, Any]]:
    ws = (AS_OF + timedelta(days=start_days)).isoformat()
    we = (AS_OF + timedelta(days=end_days)).isoformat()
    return [r for r in rows if r.get("End Date") and ws <= r["End Date"] <= we]


# --------------------------------------------------------------------------- #
# Mock USAspending API v2 (same paths / page semantics as the real upstream)
# --------------------------------------------------------------------------- #
class FakeUsaSpending:
    def __init__(self, rows: list[dict[str, Any]] | None = None, agencies: list[dict[str, Any]] | None = None):
        self.rows = list(DATASET if rows is None else rows)
        self.agencies = AGENCIES if agencies is None else agencies
        self.calls: list[str] = []
        self.search_bodies: list[dict[str, Any]] = []
        self.count_bodies: list[dict[str, Any]] = []
        self.count_override: int | None = None
        self.fail_count = False
        self.fail_search = False
        self.search_422 = False
        self.count_403_remaining = 0
        self.search_403_remaining = 0
        self.count_403_served = 0

    def filtered(self, filters: dict[str, Any]) -> list[dict[str, Any]]:
        rows = self.rows
        if "award_amounts" in filters:
            lb = float(filters["award_amounts"][0].get("lower_bound", 0))
            rows = [r for r in rows if float(r.get("Award Amount") or 0) >= lb]
        if "agencies" in filters:
            name = filters["agencies"][0].get("name")
            rows = [r for r in rows if r.get("Awarding Agency") == name]
        if "naics_codes" in filters:
            codes = [str(c) for c in filters["naics_codes"]]
            rows = [r for r in rows if any(str(r.get("naics_code") or "").startswith(c) for c in codes)]
        return rows

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(f"{request.method} {path}")

        if "spending_by_award_count" in path:
            body = json.loads(request.content.decode("utf-8"))
            self.count_bodies.append(body)
            if self.count_403_remaining > 0:
                self.count_403_remaining -= 1
                self.count_403_served += 1
                return httpx.Response(403, text="<HTML><TITLE>Access Denied</TITLE></HTML>")
            if self.fail_count:
                return httpx.Response(503, json={"detail": "simulated USAspending outage"})
            n = self.count_override
            if n is None:
                n = len(self.filtered(body.get("filters") or {}))
            return httpx.Response(200, json={"results": {"contracts": n}, "spending_level": "awards"})

        if path.endswith("/spending_by_award/"):
            body = json.loads(request.content.decode("utf-8"))
            self.search_bodies.append(body)
            if self.search_403_remaining > 0:
                self.search_403_remaining -= 1
                return httpx.Response(403, text="<HTML><TITLE>Access Denied</TITLE></HTML>")
            if self.fail_search:
                return httpx.Response(503, json={"detail": "simulated USAspending outage"})
            if self.search_422:
                return httpx.Response(422, json={"detail": "Field 'limit' value '200' is above max '100'"})
            rows = self.filtered(body.get("filters") or {})
            page = int(body.get("page") or 1)
            limit = int(body.get("limit") or 10)
            if page * limit > MAX_RESULT_LIMIT:
                return httpx.Response(422, json={"detail": "Page is over the maximum result limit 50000."})
            start = (page - 1) * limit
            return httpx.Response(
                200,
                json={
                    "results": rows[start : start + limit],
                    "page_metadata": {"page": page, "hasNext": page * limit < len(rows)},
                },
            )

        if "toptier_agencies" in path:
            return httpx.Response(200, json={"results": self.agencies})

        return httpx.Response(500, json={"detail": f"unexpected path {path}"})


@pytest.fixture(autouse=True)
def _clear_caches():
    clear_all_caches()
    yield
    clear_all_caches()


@pytest.fixture
def fake() -> FakeUsaSpending:
    return FakeUsaSpending()


@pytest.fixture
def client(fake: FakeUsaSpending):
    http = httpx.Client(transport=httpx.MockTransport(fake.handle), headers={"User-Agent": "pytest"})

    def _override():
        yield UsaSpendingClient(http)

    app.dependency_overrides[get_source_client] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    http.close()


def _post(client: TestClient, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    r = client.post(path, json=body or {})
    assert r.status_code == 200, r.text
    return r.json()


# --------------------------------------------------------------------------- #
# Unit: score components
# --------------------------------------------------------------------------- #
def test_value_points_anchors():
    assert value_points(1_000_000) == 0.0
    assert value_points(500_000) == 0.0
    assert value_points(30_000_000) == 19.7
    assert value_points(100_000_000) == 26.7
    assert value_points(1_000_000_000) == 40.0
    assert value_points(10_000_000_000) == 40.0  # clamped
    assert value_points(None) == 0.0
    assert value_points(0) == 0.0


def test_timing_points_curve():
    assert timing_points(0) == 10.0
    assert timing_points(30) == 10.0
    assert timing_points(45) == 20.0
    assert timing_points(60) == 30.0
    assert timing_points(90) == 30.0
    assert timing_points(120) == 30.0
    assert timing_points(150) == 21.0
    assert timing_points(180) == 12.0
    assert timing_points(270) == 8.6
    assert timing_points(365) == 5.0
    assert timing_points(548) == 2.5
    assert timing_points(730) == 0.0
    assert timing_points(900) == 0.0


def test_term_points():
    assert term_points(None) == 0.0
    assert term_points(0) == 0.0
    assert term_points(-30) == 0.0
    assert term_points(365) == 3.0
    assert term_points(913) == 7.5
    assert term_points(1826) == 15.0
    assert term_points(5000) == 15.0


def test_award_type_points():
    assert award_type_points("DEFINITIVE CONTRACT") == 15.0
    assert award_type_points("DELIVERY ORDER") == 11.0
    assert award_type_points("BPA CALL") == 8.0
    assert award_type_points("PURCHASE ORDER") == 5.0
    assert award_type_points("delivery order") == 11.0
    assert award_type_points("SOMETHING ELSE") == 7.0
    assert award_type_points(None) == 7.0
    assert AWARD_TYPE_POINTS["DEFINITIVE CONTRACT"] == 15.0


def test_priority_band_thresholds():
    assert priority_for_score(100.0) == PRIORITY_ENGAGE_NOW
    assert priority_for_score(ENGAGE_NOW_THRESHOLD) == PRIORITY_ENGAGE_NOW
    assert priority_for_score(79.9) == PRIORITY_TRACK
    assert priority_for_score(TRACK_THRESHOLD) == PRIORITY_TRACK
    assert priority_for_score(64.9) == PRIORITY_PIPELINE
    assert priority_for_score(0.0) == PRIORITY_PIPELINE


def test_exposure_bands():
    assert exposure_band(1_000_000_000) == "CRITICAL"
    assert exposure_band(999_999_999) == "HIGH"
    assert exposure_band(250_000_000) == "HIGH"
    assert exposure_band(249_999_999) == "MEDIUM"
    assert exposure_band(50_000_000) == "MEDIUM"
    assert exposure_band(49_999_999) == "LOW"
    assert exposure_band(0) == "LOW"


def test_clean_description_handles_whitespace_and_truncation():
    text, truncated = clean_description("  hello   world \n second line ")
    assert text == "hello world second line"
    assert truncated is False

    assert clean_description(None) == (None, False)
    assert clean_description("   ") == (None, False)

    long_text = "A" * 500
    text, truncated = clean_description(long_text)
    assert truncated is True
    assert text is not None and len(text) == 400 and text.endswith("…")


def test_clean_description_drops_raw_fpds_record():
    raw = "200605!002452!2100!W15P7T!USA COMMUNICATIONS-ELECTRONICS  !W15P7T05DS205  !A!N! !N!0009"
    assert clean_description(raw) == (None, True)


def test_parse_date_and_page_bounds():
    assert _parse_date("2027-03-31") == date(2027, 3, 31)
    assert _parse_date("2027-03-31T00:00:00Z") == date(2027, 3, 31)
    assert _parse_date(None) is None
    assert _parse_date("garbage") is None
    assert _page_date_bounds([]) == (None, None)
    assert _page_date_bounds([{"End Date": None}, {"End Date": "2027-01-01"}]) == (date(2027, 1, 1), date(2027, 1, 1))
    assert _page_date_bounds([{"End Date": "2027-02-01"}, {"End Date": "2027-01-01"}]) == (
        date(2027, 1, 1),
        date(2027, 2, 1),
    )


def test_resolve_agency_name_name_abbreviation_slug():
    assert resolve_agency_name(AGENCIES, "Department of Defense") == "Department of Defense"
    assert resolve_agency_name(AGENCIES, "department of defense") == "Department of Defense"
    assert resolve_agency_name(AGENCIES, "DOD") == "Department of Defense"
    assert resolve_agency_name(AGENCIES, "department-of-defense") == "Department of Defense"
    assert resolve_agency_name(AGENCIES, "VA") == "Department of Veterans Affairs"


def test_resolve_agency_name_unknown_raises_with_hint():
    with pytest.raises(InputError) as exc:
        resolve_agency_name(AGENCIES, "Department of Defnse")
    assert "Department of Defense" in str(exc.value)
    with pytest.raises(InputError):
        resolve_agency_name(AGENCIES, "   ")


# --------------------------------------------------------------------------- #
# Unit: score_contract and the aggregation helpers
# --------------------------------------------------------------------------- #
def test_score_contract_from_real_fixture_row():
    row = REAL_SAMPLE[0]
    c = score_contract(row, AS_OF)
    b = c["score_breakdown"]
    assert c["award_id"] == row["Award ID"]
    assert c["incumbent"] == row["Recipient Name"]
    assert c["award_amount"] == row["Award Amount"]
    assert c["recompete_score"] == b["recompete_score"]
    assert c["recompete_score"] == round(
        b["value_points"] + b["timing_points"] + b["term_points"] + b["award_type_points"], 1
    )
    assert 0.0 <= c["recompete_score"] <= 100.0
    assert c["priority"] in (PRIORITY_ENGAGE_NOW, PRIORITY_TRACK, PRIORITY_PIPELINE)
    assert c["priority"] == priority_for_score(c["recompete_score"])
    assert c["recommended_action"]["code"] == c["priority"]
    assert c["recommended_action"]["steps"]
    assert c["links"]["usaspending"].startswith("https://www.usaspending.gov/award/CONT_AWD_")
    assert c["days_until_expiration"] == (date.fromisoformat(row["End Date"]) - AS_OF).days
    assert c["naics"]["code"] == row["NAICS"]["code"]
    assert c["psc"]["code"] == row["PSC"]["code"]


def test_score_contract_all_real_samples_are_consistent():
    for row in REAL_SAMPLE:
        c = score_contract(row, AS_OF)
        b = c["score_breakdown"]
        assert b["value_points"] == value_points(row["Award Amount"])
        assert b["timing_points"] == timing_points(c["days_until_expiration"])
        assert b["term_points"] == term_points(c["term_days"])
        assert b["award_type_points"] == award_type_points(row["Contract Award Type"])
        assert c["recompete_score"] == min(100.0, b["raw_total"])


def test_score_contract_missing_dates_are_safe():
    row = dict(REAL_SAMPLE[0])
    row["End Date"] = None
    row["Start Date"] = None
    c = score_contract(row, AS_OF)
    assert c["days_until_expiration"] is None
    assert c["term_days"] is None
    assert c["score_breakdown"]["timing_points"] == 0.0
    assert c["score_breakdown"]["term_points"] == 0.0
    assert c["end_date"] is None


def test_score_contract_negative_term_gets_zero_term_points():
    row = dict(REAL_SAMPLE[0])
    row["Start Date"] = "2030-01-01"
    row["End Date"] = "2027-01-01"
    c = score_contract(row, date(2026, 12, 23))
    assert c["term_days"] < 0
    assert c["score_breakdown"]["term_points"] == 0.0


def test_score_contract_engage_now_action_mentions_agency_and_link():
    row = {
        "Award ID": "TEST-1",
        "Recipient Name": "BIG INC",
        "Start Date": "2020-01-01",
        "End Date": (AS_OF + timedelta(days=90)).isoformat(),
        "Award Amount": 2_000_000_000.0,
        "Awarding Agency": "Department of Defense",
        "Awarding Sub Agency": "Department of the Navy",
        "Description": "Test requirement",
        "generated_internal_id": "CONT_AWD_TEST-1",
        "NAICS": {"code": "541330", "description": "ENGINEERING SERVICES"},
        "PSC": {"code": "R414", "description": "SYSTEMS ENGINEERING SERVICES"},
        "Contract Award Type": "DEFINITIVE CONTRACT",
    }
    c = score_contract(row, AS_OF)
    assert c["priority"] == PRIORITY_ENGAGE_NOW
    assert c["recompete_score"] == 100.0
    steps = " ".join(c["recommended_action"]["steps"])
    assert "Department of the Navy" in steps
    assert "https://www.usaspending.gov/award/CONT_AWD_TEST-1" in steps


def test_sort_contracts_variants():
    scored = score_contracts(REAL_SAMPLE, AS_OF)
    by_score = sort_contracts(scored, "recompete_score")
    scores = [c["recompete_score"] for c in by_score]
    assert scores == sorted(scores, reverse=True)

    by_amount = sort_contracts(scored, "award_amount")
    amounts = [c["award_amount"] for c in by_amount]
    assert amounts == sorted(amounts, reverse=True)

    by_days = sort_contracts(scored, "days_until_expiration")
    days = [c["days_until_expiration"] for c in by_days]
    assert days == sorted(days)


def test_build_recompetes_ranks_and_summary():
    scored = score_contracts(REAL_SAMPLE, AS_OF)
    out = build_recompetes(scored, limit=5, sort_by="recompete_score", include_breakdown=False)
    assert [c["rank"] for c in out["recompetes"]] == [1, 2, 3, 4, 5]
    assert all("score_breakdown" not in c for c in out["recompetes"])
    s = out["summary"]
    assert s["contracts_in_window"] == len(REAL_SAMPLE)
    assert s["returned"] == 5
    assert s["by_priority"][PRIORITY_ENGAGE_NOW] + s["by_priority"][PRIORITY_TRACK] + s["by_priority"][PRIORITY_PIPELINE] == len(REAL_SAMPLE)
    assert s["total_expiring_value"] == round(sum(r["Award Amount"] for r in REAL_SAMPLE), 2)


def test_build_agency_pipeline_groups_sum_to_total():
    scored = score_contracts(REAL_SAMPLE, AS_OF)
    out = build_agency_pipeline(scored, group_by="toptier", limit=50, include_top_contracts=True)
    total = sum(g["total_expiring_value"] for g in out["pipeline"])
    assert round(total, 2) == round(sum(c["award_amount"] for c in scored), 2)
    assert out["pipeline"][0]["rank"] == 1
    assert len(out["pipeline"][0]["top_contracts"]) <= 3
    assert out["summary"]["groups_in_window"] == len(out["pipeline"])


def test_build_incumbent_exposure_groups_and_bands():
    scored = score_contracts(REAL_SAMPLE, AS_OF)
    out = build_incumbent_exposure(
        scored, limit=50, min_exposure_amount=None, recipient_contains=None, include_top_contracts=True
    )
    values = [g["exposure_value"] for g in out["incumbents"]]
    assert values == sorted(values, reverse=True)
    assert round(sum(values), 2) == round(sum(c["award_amount"] for c in scored), 2)
    for g in out["incumbents"]:
        assert g["exposure_band"] == exposure_band(g["exposure_value"])


# --------------------------------------------------------------------------- #
# Integration: health / index / OpenAPI
# --------------------------------------------------------------------------- #
def test_health_and_index(client: TestClient, fake: FakeUsaSpending):
    h = client.get("/health")
    assert h.status_code == 200
    j = h.json()
    assert j["status"] == "ok"
    assert j["version"] == "1.0.0"
    assert "usaspending_award_search" in j["sources"]

    r = client.get("/")
    assert r.status_code == 200
    root = r.json()
    assert root["service"] == "usaspending-recompete-radar"
    assert "POST /v1/recompetes" in root["endpoints"]
    assert root["scoring"]["formula"].startswith("recompete_score = ")


def test_openapi_operation_ids_are_stable(client: TestClient):
    spec = client.get("/openapi.json").json()
    ops = {}
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            ops[op["operationId"]] = (method.upper(), path)
    assert ops["health_check"] == ("GET", "/health")
    assert ops["service_index"] == ("GET", "/")
    assert ops["recompete_radar"] == ("POST", "/v1/recompetes")
    assert ops["agency_recompete_pipeline"] == ("POST", "/v1/agency-pipeline")
    assert ops["incumbent_recompete_exposure"] == ("POST", "/v1/incumbent-exposure")
    assert len(ops) == 5


def test_openapi_request_schemas_have_examples(client: TestClient):
    spec = client.get("/openapi.json").json()
    for name in ("RecompetesRequest", "AgencyPipelineRequest", "IncumbentExposureRequest"):
        schema = spec["components"]["schemas"][name]
        assert "example" in schema
        props = schema["properties"]
        for field in ("window_start_days", "window_end_days", "min_award_amount", "awarding_agency", "naics_codes"):
            assert field in props


# --------------------------------------------------------------------------- #
# Integration: POST /v1/recompetes
# --------------------------------------------------------------------------- #
def test_recompetes_default_window_matches_dataset(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"limit": 100})
    exp = expected_window_rows(DATASET, 30, 180)
    assert j["endpoint"] == "recompetes"
    assert j["api_version"] == "1.0.0"
    assert j["request_id"]
    assert j["window"]["as_of"] == AS_OF.isoformat()
    assert j["window"]["start_date"] == (AS_OF + timedelta(days=30)).isoformat()
    assert j["window"]["end_date"] == (AS_OF + timedelta(days=180)).isoformat()
    assert j["summary"]["contracts_in_window"] == len(exp)
    assert j["summary"]["returned"] == min(100, len(exp))
    assert j["scan"]["universe_total"] == len(DATASET)
    assert j["scan"]["truncated"] is False
    assert j["scan"]["slice_cache_hit"] is False

    for i, c in enumerate(j["recompetes"], start=1):
        assert c["rank"] == i
        assert 30 <= c["days_until_expiration"] <= 180
        assert c["priority"] == priority_for_score(c["recompete_score"])
        assert "score_breakdown" in c
        assert c["links"]["usaspending"].startswith("https://www.usaspending.gov/award/")

    scores = [c["recompete_score"] for c in j["recompetes"]]
    assert scores == sorted(scores, reverse=True)

    # every window row must be present in the dataset filter and the scan must be cheap
    assert j["scan"]["pages_probed"] < j["scan"]["universe_max_page"]
    assert j["scan"]["pages_fetched"] <= j["scan"]["universe_max_page"]


def test_recompetes_page_probing_fetches_only_window_pages(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"limit": 5})
    max_page = j["scan"]["universe_max_page"]
    fetched = j["scan"]["pages_fetched"]
    # 1500 rows → 15 pages; the window is a slice of them (dozens), not the whole universe.
    assert max_page == 15
    assert fetched < max_page


def test_recompetes_ranked_lead_has_expected_fields(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"limit": 3})
    top = j["recompetes"][0]
    for key in (
        "award_id",
        "generated_internal_id",
        "incumbent",
        "awarding_agency",
        "awarding_sub_agency",
        "agency_slug",
        "contract_award_type",
        "naics",
        "psc",
        "description",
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
    ):
        assert key in top, key
    assert top["recommended_action"]["steps"]
    assert top["score_breakdown"]["formula"] == "value_points + timing_points + term_points + award_type_points"


def test_recompetes_sort_by_days_until_expiration(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"limit": 10, "sort_by": "days_until_expiration"})
    days = [c["days_until_expiration"] for c in j["recompetes"]]
    assert days == sorted(days)
    assert j["summary"]["sort_by"] == "days_until_expiration"


def test_recompetes_sort_by_award_amount(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"limit": 10, "sort_by": "award_amount"})
    amounts = [c["award_amount"] for c in j["recompetes"]]
    assert amounts == sorted(amounts, reverse=True)


def test_recompetes_include_breakdown_false(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"limit": 3, "include_breakdown": False})
    assert all("score_breakdown" not in c for c in j["recompetes"])


def test_recompetes_custom_window(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"window_start_days": 60, "window_end_days": 120, "limit": 100})
    exp = expected_window_rows(DATASET, 60, 120)
    assert j["summary"]["contracts_in_window"] == len(exp)
    assert all(60 <= c["days_until_expiration"] <= 120 for c in j["recompetes"])


def test_recompetes_agency_filter_case_insensitive(client: TestClient, fake: FakeUsaSpending):
    j = _post(
        client,
        "/v1/recompetes",
        {"awarding_agency": "department of defense", "limit": 100},
    )
    assert j["window"]["used_awarding_agency"] == "Department of Defense"
    assert all(c["awarding_agency"] == "Department of Defense" for c in j["recompetes"])
    sent = fake.count_bodies[-1]["filters"]["agencies"][0]
    assert sent == {"type": "awarding", "tier": "toptier", "name": "Department of Defense"}


def test_recompetes_agency_filter_accepts_abbreviation(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"awarding_agency": "VA", "limit": 5})
    assert j["window"]["used_awarding_agency"] == "Department of Veterans Affairs"
    assert all(c["awarding_agency"] == "Department of Veterans Affairs" for c in j["recompetes"])


def test_recompetes_unknown_agency_returns_422(client: TestClient, fake: FakeUsaSpending):
    r = client.post("/v1/recompetes", json={"awarding_agency": "Ministry of Silly Walks"})
    assert r.status_code == 422
    assert "Unknown awarding_agency" in r.json()["detail"]


def test_recompetes_naics_filter(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"naics_codes": ["541512", "541330"], "limit": 100})
    assert j["window"]["used_naics_codes"] == ["541512", "541330"]
    assert all(c["naics"]["code"] in ("541512", "541330") for c in j["recompetes"])
    assert fake.count_bodies[-1]["filters"]["naics_codes"] == ["541512", "541330"]


def test_recompetes_naics_accepts_comma_string(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"naics_codes": "541512, 541330", "limit": 5})
    assert j["window"]["used_naics_codes"] == ["541512", "541330"]


def test_recompetes_universe_cap_returns_422(client: TestClient, fake: FakeUsaSpending):
    fake.count_override = 230_268
    r = client.post("/v1/recompetes", json={"min_award_amount": 5_000_000})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert "230,268" in detail
    assert f"{MAX_RESULT_LIMIT:,}" in detail
    assert "min_award_amount" in detail
    assert support_cap_error(230_268, 5_000_000) == detail


def test_recompetes_min_award_amount_filters_universe(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"min_award_amount": 500_000_000, "limit": 100})
    exp_universe = [r for r in DATASET if r["Award Amount"] >= 500_000_000]
    assert j["scan"]["universe_total"] == len(exp_universe)
    assert all(c["award_amount"] >= 500_000_000 for c in j["recompetes"])


def test_recompetes_empty_window_when_no_page_reaches_window(client: TestClient, fake: FakeUsaSpending):
    # dataset ends at as_of-21d, so no page reaches the 30-180 day window
    fake.rows = make_dataset(AS_OF, n=100)
    j = _post(client, "/v1/recompetes", {})
    assert j["summary"]["contracts_in_window"] == 0
    assert j["recompetes"] == []
    assert j["summary"]["total_expiring_value"] == 0
    assert j["summary"]["avg_recompete_score"] is None
    assert j["scan"]["first_window_page"] is None
    assert j["scan"]["universe_total"] == 100


def test_recompetes_zero_universe(client: TestClient, fake: FakeUsaSpending):
    fake.count_override = 0
    j = _post(client, "/v1/recompetes", {})
    assert j["scan"]["universe_total"] == 0
    assert j["summary"]["contracts_in_window"] == 0
    assert j["recompetes"] == []
    assert not fake.search_bodies  # no page fetched when the universe is empty


def test_recompetes_slice_cache_hit_on_second_call(client: TestClient, fake: FakeUsaSpending):
    first = _post(client, "/v1/recompetes", {"limit": 5})
    assert first["scan"]["slice_cache_hit"] is False
    calls_after_first = len(fake.calls)

    second = _post(client, "/v1/recompetes", {"limit": 10, "sort_by": "award_amount"})
    assert second["scan"]["slice_cache_hit"] is True
    assert len(fake.calls) == calls_after_first  # served from the in-process slice cache
    assert second["summary"]["contracts_in_window"] == first["summary"]["contracts_in_window"]


def test_recompetes_truncated_flag_when_page_budget_is_hit(client: TestClient, fake: FakeUsaSpending, monkeypatch):
    monkeypatch.setenv("MAX_WINDOW_PAGES", "1")
    j = _post(client, "/v1/recompetes", {"limit": 5})
    assert j["scan"]["truncated"] is True
    assert j["scan"]["pages_fetched"] == 1
    # the first window page (page 2: days -20..79) holds the 50 rows at day 30..79
    assert j["summary"]["contracts_in_window"] == 50


def test_recompetes_upstream_failure_returns_503(client: TestClient, fake: FakeUsaSpending):
    fake.fail_search = True
    r = client.post("/v1/recompetes", json={})
    assert r.status_code == 503
    assert "USAspending" in r.json()["detail"]


def test_recompetes_upstream_count_failure_returns_503(client: TestClient, fake: FakeUsaSpending):
    fake.fail_count = True
    r = client.post("/v1/recompetes", json={})
    assert r.status_code == 503


def test_recompetes_upstream_422_maps_to_422(client: TestClient, fake: FakeUsaSpending):
    fake.search_422 = True
    r = client.post("/v1/recompetes", json={})
    assert r.status_code == 422
    assert "USAspending rejected the query" in r.json()["detail"]


def test_edge_403_is_retried_and_succeeds(fake: FakeUsaSpending, monkeypatch):
    fake.rows = make_dataset(AS_OF, n=300)
    fake.count_403_remaining = 2
    http = httpx.Client(transport=httpx.MockTransport(fake.handle), headers={"User-Agent": "pytest"})
    client_sc = UsaSpendingClient(http, max_retries=3)
    # do not actually wait in the unit test: skip the shared throttle backoff
    monkeypatch.setattr(client_sc, "_back_off", lambda seconds: None)
    try:
        n = client_sc.award_count(
            {"award_type_codes": ["A", "B", "C", "D"], "award_amounts": [{"lower_bound": 30_000_000}]}
        )
        assert n == 300
        assert fake.count_403_served == 2
    finally:
        http.close()


def test_edge_403_persistent_maps_to_503(fake: FakeUsaSpending, monkeypatch):
    fake.rows = make_dataset(AS_OF, n=300)
    fake.count_403_remaining = 99
    http = httpx.Client(transport=httpx.MockTransport(fake.handle), headers={"User-Agent": "pytest"})
    client_sc = UsaSpendingClient(http, max_retries=1)
    monkeypatch.setattr(client_sc, "_back_off", lambda seconds: None)

    def _override():
        yield client_sc

    app.dependency_overrides[get_source_client] = _override
    try:
        with TestClient(app) as c:
            r = c.post("/v1/recompetes", json={})
        assert r.status_code == 503
        assert "403" in r.json()["detail"]
    finally:
        app.dependency_overrides.clear()
        http.close()


@pytest.mark.parametrize(
    "body",
    [
        {"window_start_days": 60, "window_end_days": 30},
        {"window_start_days": -1},
        {"window_end_days": 0},
        {"limit": 0},
        {"limit": 101},
        {"sort_by": "unknown"},
        {"naics_codes": ["abc"]},
        {"naics_codes": ["1234567"]},
        {"min_award_amount": 1000},
    ],
)
def test_recompetes_validation_errors(client: TestClient, fake: FakeUsaSpending, body):
    r = client.post("/v1/recompetes", json=body)
    assert r.status_code == 422, (body, r.text)


def test_recompetes_naics_more_than_ten_rejected(client: TestClient, fake: FakeUsaSpending):
    r = client.post("/v1/recompetes", json={"naics_codes": [f"5415{i:02d}" for i in range(11)]})
    assert r.status_code == 422


def test_recompetes_duplicate_rows_are_deduped():
    from app import radar
    from app.sources import clear_cache

    rows = make_dataset(AS_OF, n=400)
    window_rows = expected_window_rows(rows, 30, 180)
    target = window_rows[10]
    idx = next(i for i, r in enumerate(rows) if r["generated_internal_id"] == target["generated_internal_id"])
    rows.insert(idx + 1, dict(rows[idx]))  # duplicate keeps the End-Date sort order

    fake = FakeUsaSpending(rows=rows)
    http = httpx.Client(transport=httpx.MockTransport(fake.handle), headers={"User-Agent": "pytest"})
    try:
        clear_cache()
        radar.clear_slice_cache()
        sl = radar.get_window_slice(UsaSpendingClient(http), WindowQuery(as_of=AS_OF))
        keys = [r["generated_internal_id"] for r in sl.rows]
        assert len(keys) == len(set(keys))
        assert sl.stats["contracts_in_window"] == len(window_rows)  # duplicate did not inflate the count
        assert sl.stats["contracts_in_window"] == len(keys)
    finally:
        http.close()


# --------------------------------------------------------------------------- #
# Integration: POST /v1/agency-pipeline
# --------------------------------------------------------------------------- #
def test_agency_pipeline_toptier(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/agency-pipeline", {"limit": 10})
    assert j["endpoint"] == "agency_pipeline"
    assert j["group_by"] == "toptier"
    pipeline = j["pipeline"]
    assert len(pipeline) == len(AGENCY_CYCLE)
    values = [g["total_expiring_value"] for g in pipeline]
    assert values == sorted(values, reverse=True)
    assert [g["rank"] for g in pipeline] == list(range(1, len(pipeline) + 1))

    exp = expected_window_rows(DATASET, 30, 180)
    assert j["summary"]["contracts_in_window"] == len(exp)
    assert round(sum(g["expiring_contracts"] for g in pipeline)) == len(exp)
    assert round(sum(g["total_expiring_value"] for g in pipeline), 2) == j["summary"]["total_expiring_value"]
    assert abs(sum(g["share_of_window_value"] for g in pipeline) - 1.0) < 0.01
    for g in pipeline:
        assert len(g["top_contracts"]) <= 3
        assert g["by_priority"][PRIORITY_ENGAGE_NOW] >= 0

    dod = next(g for g in pipeline if g["agency_name"] == "Department of Defense")
    assert dod["agency_slug"] == "department-of-defense"


def test_agency_pipeline_subtier(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/agency-pipeline", {"group_by": "subtier", "limit": 20})
    assert j["group_by"] == "subtier"
    names = {g["agency_name"] for g in j["pipeline"]}
    assert "Department of the Army" in names
    assert all(g["agency_slug"] is None for g in j["pipeline"])


def test_agency_pipeline_limit_and_no_top_contracts(client: TestClient, fake: FakeUsaSpending):
    j = _post(
        client,
        "/v1/agency-pipeline",
        {"limit": 2, "include_top_contracts": False},
    )
    assert len(j["pipeline"]) == 2
    assert j["summary"]["groups_in_window"] == len(AGENCY_CYCLE)
    assert all(g["top_contracts"] == [] for g in j["pipeline"])


def test_agency_pipeline_accepts_naics_filter(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/agency-pipeline", {"naics_codes": ["541512"], "limit": 10})
    assert j["window"]["used_naics_codes"] == ["541512"]
    assert j["summary"]["contracts_in_window"] == len(
        [r for r in expected_window_rows(DATASET, 30, 180) if r["naics_code"] == "541512"]
    )


def test_agency_pipeline_validation_errors(client: TestClient, fake: FakeUsaSpending):
    assert client.post("/v1/agency-pipeline", json={"group_by": "nope"}).status_code == 422
    assert client.post("/v1/agency-pipeline", json={"window_start_days": 200, "window_end_days": 100}).status_code == 422
    assert client.post("/v1/agency-pipeline", json={"limit": 0}).status_code == 422


# --------------------------------------------------------------------------- #
# Integration: POST /v1/incumbent-exposure
# --------------------------------------------------------------------------- #
def test_incumbent_exposure_ranking(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/incumbent-exposure", {"limit": 10})
    assert j["endpoint"] == "incumbent_exposure"
    inc = j["incumbents"]
    assert len(inc) == 10
    assert [g["rank"] for g in inc] == list(range(1, 11))
    values = [g["exposure_value"] for g in inc]
    assert values == sorted(values, reverse=True)

    exp = expected_window_rows(DATASET, 30, 180)
    assert j["summary"]["contracts_in_window"] == len(exp)
    assert j["summary"]["incumbents_in_window"] == len({r["Recipient Name"] for r in exp})
    for g in inc:
        assert g["exposure_band"] == exposure_band(g["exposure_value"])
        assert len(g["top_contracts"]) <= 3
        assert g["top_agencies"]
        assert 0.0 <= g["share_of_window_value"] <= 1.0


def test_incumbent_exposure_full_sum_equals_window_total(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/incumbent-exposure", {"limit": 100})
    assert round(sum(g["exposure_value"] for g in j["incumbents"]), 2) == j["summary"]["total_exposure_value"]


def test_incumbent_exposure_recipient_contains(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/incumbent-exposure", {"recipient_contains": "incumbent 0", "limit": 100})
    assert j["incumbents"]
    assert all("incumbent 0" in g["incumbent"].lower() for g in j["incumbents"])


def test_incumbent_exposure_min_exposure_amount(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/incumbent-exposure", {"min_exposure_amount": 500_000_000, "limit": 100})
    assert all(g["exposure_value"] >= 500_000_000 for g in j["incumbents"])


def test_incumbent_exposure_no_top_contracts(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/incumbent-exposure", {"limit": 3, "include_top_contracts": False})
    assert all(g["top_contracts"] == [] for g in j["incumbents"])


def test_incumbent_exposure_validation_errors(client: TestClient, fake: FakeUsaSpending):
    assert client.post("/v1/incumbent-exposure", json={"limit": 0}).status_code == 422
    assert client.post("/v1/incumbent-exposure", json={"min_exposure_amount": -5}).status_code == 422
    assert client.post("/v1/incumbent-exposure", json={"window_start_days": 50, "window_end_days": 50}).status_code == 422


def test_three_endpoints_share_one_slice(client: TestClient, fake: FakeUsaSpending):
    a = _post(client, "/v1/recompetes", {"limit": 3})
    b = _post(client, "/v1/agency-pipeline", {"limit": 3})
    c = _post(client, "/v1/incumbent-exposure", {"limit": 3})
    assert a["scan"]["slice_cache_hit"] is False
    assert b["scan"]["slice_cache_hit"] is True
    assert c["scan"]["slice_cache_hit"] is True
    assert a["summary"]["contracts_in_window"] == b["summary"]["contracts_in_window"] == c["summary"]["contracts_in_window"]


# --------------------------------------------------------------------------- #
# Integration: gateway guard + response metadata
# --------------------------------------------------------------------------- #
def test_proxy_secret_guard(client: TestClient, fake: FakeUsaSpending, monkeypatch):
    monkeypatch.setenv("RAPIDAPI_PROXY_SECRET", "s3cret")
    assert client.post("/v1/recompetes", json={}).status_code == 401
    assert client.post("/v1/recompetes", json={}, headers={"X-RapidAPI-Proxy-Secret": "wrong"}).status_code == 401
    ok = client.post("/v1/recompetes", json={"limit": 1}, headers={"X-RapidAPI-Proxy-Secret": "s3cret"})
    assert ok.status_code == 200
    # health and index stay public
    assert client.get("/health").status_code == 200
    assert client.get("/").status_code == 200


def test_response_carries_data_source_and_scoring_model(client: TestClient, fake: FakeUsaSpending):
    j = _post(client, "/v1/recompetes", {"limit": 1})
    assert j["data_source"]["award_type_codes"] == ["A", "B", "C", "D"]
    assert "api.usaspending.gov" in j["data_source"]["award_search_endpoint"]
    assert j["scoring_model"]["value_points"]["max"] == 40
    assert j["scoring_model"]["priority_bands"]["ENGAGE_NOW"] == "80-100"
    assert "not affiliated" in j["disclaimer"].lower() or "not affiliated" in j["disclaimer"].lower()
    assert j["scan"]["universe_cap"] == MAX_RESULT_LIMIT == 50_000
    assert PAGE_LIMIT == 100
    assert DEFAULT_MIN_AWARD_AMOUNT == 30_000_000.0


def test_window_query_filters_and_cache_key():
    q = WindowQuery(
        as_of=date(2026, 12, 23),
        window_start_days=30,
        window_end_days=180,
        min_award_amount=30_000_000,
        awarding_agency="Department of Defense",
        naics_codes=("541512",),
    )
    f = q.filters()
    assert f["award_type_codes"] == ["A", "B", "C", "D"]
    assert f["award_amounts"] == [{"lower_bound": 30_000_000.0}]
    assert f["agencies"] == [{"type": "awarding", "tier": "toptier", "name": "Department of Defense"}]
    assert f["naics_codes"] == ["541512"]
    assert q.window_start == date(2027, 1, 22)
    assert q.window_end == date(2027, 6, 21)
    assert q.cache_key()[0] == "2026-12-23"
    q2 = WindowQuery(as_of=date(2026, 12, 23), awarding_agency="department of defense", naics_codes=("541512",))
    assert q.cache_key() == q2.cache_key()


# --------------------------------------------------------------------------- #
# Live smoke (real api.usaspending.gov)
# --------------------------------------------------------------------------- #
@pytest.mark.live
def test_live_recompete_radar_end_to_end():
    """One live scan of the default 30–180 day window ($30M+ universe), then cache hits."""
    with TestClient(app) as c:
        r = c.post("/v1/recompetes", json={"limit": 10})
        assert r.status_code == 200, r.text
        j = r.json()

        assert j["window"]["window_end_days"] == 180
        assert j["scan"]["universe_total"] > 10_000
        assert j["scan"]["truncated"] is False
        assert j["scan"]["slice_cache_hit"] is False
        s = j["summary"]
        assert s["contracts_in_window"] > 100
        assert s["total_expiring_value"] > 1e9
        assert s["returned"] == 10
        assert len(j["recompetes"]) == 10

        scores = [x["recompete_score"] for x in j["recompetes"]]
        assert scores == sorted(scores, reverse=True)
        for i, lead in enumerate(j["recompetes"], start=1):
            assert lead["rank"] == i
            assert 30 <= lead["days_until_expiration"] <= 180
            assert 0.0 <= lead["recompete_score"] <= 100.0
            assert lead["priority"] in ("ENGAGE_NOW", "TRACK", "PIPELINE")
            assert lead["links"]["usaspending"].startswith("https://www.usaspending.gov/award/")
            assert lead["incumbent"]
            assert lead["award_amount"] >= 30_000_000

        # same window → slice cache hit, no extra upstream scan
        r2 = c.post("/v1/recompetes", json={"limit": 3, "sort_by": "days_until_expiration"})
        assert r2.status_code == 200
        j2 = r2.json()
        assert j2["scan"]["slice_cache_hit"] is True
        assert j2["summary"]["contracts_in_window"] == s["contracts_in_window"]

        # agency pipeline reuses the cached slice
        r3 = c.post("/v1/agency-pipeline", json={"group_by": "toptier", "limit": 10})
        assert r3.status_code == 200, r3.text
        j3 = r3.json()
        assert j3["scan"]["slice_cache_hit"] is True
        assert j3["pipeline"]
        assert j3["pipeline"][0]["agency_name"]
        assert j3["pipeline"][0]["total_expiring_value"] > 0
        assert j3["summary"]["contracts_in_window"] == s["contracts_in_window"]

        # incumbent exposure reuses the cached slice
        r4 = c.post("/v1/incumbent-exposure", json={"limit": 10})
        assert r4.status_code == 200, r4.text
        j4 = r4.json()
        assert j4["scan"]["slice_cache_hit"] is True
        assert len(j4["incumbents"]) == 10
        vals = [g["exposure_value"] for g in j4["incumbents"]]
        assert vals == sorted(vals, reverse=True)
        assert j4["incumbents"][0]["exposure_band"] in ("CRITICAL", "HIGH", "MEDIUM", "LOW")


@pytest.mark.live
def test_live_errors_and_filters():
    with TestClient(app) as c:
        assert c.get("/health").json()["status"] == "ok"

        # unknown agency → 422 with hint
        r = c.post("/v1/recompetes", json={"awarding_agency": "Department of Defnse"})
        assert r.status_code == 422
        assert "Unknown awarding_agency" in r.json()["detail"]

        # filter universe above the 50,000-result cap → 422
        r2 = c.post("/v1/recompetes", json={"min_award_amount": 1_000_000})
        assert r2.status_code == 422
        assert "50,000" in r2.json()["detail"]

        # a narrow agency query still works (different slice → real scan)
        r3 = c.post(
            "/v1/agency-pipeline",
            json={"awarding_agency": "Department of Veterans Affairs", "min_award_amount": 30_000_000, "limit": 5},
        )
        assert r3.status_code == 200, r3.text
        j3 = r3.json()
        assert j3["window"]["used_awarding_agency"] == "Department of Veterans Affairs"
        assert j3["summary"]["contracts_in_window"] >= 0
