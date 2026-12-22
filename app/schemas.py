"""Pydantic v2 request models (with examples + validation) for the Recompete Radar API."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

NAICS_RE = re.compile(r"^\d{2,6}$")

_WINDOW_DESCRIPTIONS = {
    "window_start_days": "Start of the expiration window, in days from today (UTC). Default 30.",
    "window_end_days": "End of the expiration window, in days from today (UTC). Default 180. Must be > window_start_days.",
    "min_award_amount": (
        "Lower bound of the USAspending award-amount filter (USD). Default 30,000,000 keeps the "
        "filter universe under the USAspending 50,000-result pagination cap (~42,600 contracts). "
        "Lower it only together with awarding_agency / naics_codes filters that keep the universe under the cap."
    ),
    "awarding_agency": (
        "Optional USAspending toptier awarding agency: canonical name (e.g. 'Department of Defense'), "
        "abbreviation (e.g. 'DOD') or slug. Case-insensitive."
    ),
    "naics_codes": "Optional NAICS codes (2–6 digits, up to 10) to narrow the scan, e.g. ['541512', '541330'].",
}


def _clean_naics(value: Any) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = [v.strip() for v in value.split(",") if v.strip()]
    out: list[str] = []
    for raw in value:
        code = str(raw).strip()
        if not NAICS_RE.match(code):
            raise ValueError(f"NAICS code '{raw}' must be 2–6 digits (e.g. '541512').")
        if code not in out:
            out.append(code)
    if not out:
        return None
    if len(out) > 10:
        raise ValueError("naics_codes accepts at most 10 codes.")
    return out


class RecompetesRequest(BaseModel):
    """POST /v1/recompetes — ranked recompete leads expiring inside the window."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "window_start_days": 30,
                "window_end_days": 180,
                "min_award_amount": 30000000,
                "awarding_agency": "Department of Defense",
                "naics_codes": ["541512", "541330"],
                "limit": 10,
                "sort_by": "recompete_score",
                "include_breakdown": True,
            }
        }
    )

    window_start_days: int = Field(30, ge=0, le=365, description=_WINDOW_DESCRIPTIONS["window_start_days"])
    window_end_days: int = Field(180, ge=1, le=730, description=_WINDOW_DESCRIPTIONS["window_end_days"])
    min_award_amount: float = Field(
        30_000_000.0, ge=1_000_000.0, le=1.0e12, description=_WINDOW_DESCRIPTIONS["min_award_amount"]
    )
    awarding_agency: str | None = Field(None, max_length=120, description=_WINDOW_DESCRIPTIONS["awarding_agency"])
    naics_codes: list[str] | None = Field(None, description=_WINDOW_DESCRIPTIONS["naics_codes"])
    limit: int = Field(25, ge=1, le=100, description="Number of ranked contracts to return (1–100).")
    sort_by: Literal["recompete_score", "days_until_expiration", "award_amount"] = Field(
        "recompete_score",
        description="Sort order: recompete_score (default), days_until_expiration (soonest first) or award_amount (largest first).",
    )
    include_breakdown: bool = Field(True, description="Include the per-contract score_breakdown in the response.")

    @field_validator("naics_codes", mode="before")
    @classmethod
    def _v_naics(cls, v: Any) -> list[str] | None:
        return _clean_naics(v)

    @field_validator("awarding_agency")
    @classmethod
    def _v_agency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @model_validator(mode="after")
    def _v_window(self) -> "RecompetesRequest":
        if self.window_end_days <= self.window_start_days:
            raise ValueError("window_end_days must be greater than window_start_days.")
        return self


class AgencyPipelineRequest(BaseModel):
    """POST /v1/agency-pipeline — expiring value grouped by awarding agency or sub-agency."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "window_start_days": 30,
                "window_end_days": 180,
                "min_award_amount": 30000000,
                "group_by": "toptier",
                "limit": 10,
                "include_top_contracts": True,
            }
        }
    )

    window_start_days: int = Field(30, ge=0, le=365, description=_WINDOW_DESCRIPTIONS["window_start_days"])
    window_end_days: int = Field(180, ge=1, le=730, description=_WINDOW_DESCRIPTIONS["window_end_days"])
    min_award_amount: float = Field(
        30_000_000.0, ge=1_000_000.0, le=1.0e12, description=_WINDOW_DESCRIPTIONS["min_award_amount"]
    )
    awarding_agency: str | None = Field(None, max_length=120, description=_WINDOW_DESCRIPTIONS["awarding_agency"])
    naics_codes: list[str] | None = Field(None, description=_WINDOW_DESCRIPTIONS["naics_codes"])
    group_by: Literal["toptier", "subtier"] = Field(
        "toptier",
        description="'toptier' groups by awarding agency (e.g. Department of Defense); 'subtier' groups by awarding sub-agency (e.g. Department of the Navy).",
    )
    limit: int = Field(15, ge=1, le=100, description="Number of agency groups to return (1–100), ranked by expiring value.")
    include_top_contracts: bool = Field(True, description="Include the top 3 contracts per agency group.")

    @field_validator("naics_codes", mode="before")
    @classmethod
    def _v_naics(cls, v: Any) -> list[str] | None:
        return _clean_naics(v)

    @field_validator("awarding_agency")
    @classmethod
    def _v_agency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @model_validator(mode="after")
    def _v_window(self) -> "AgencyPipelineRequest":
        if self.window_end_days <= self.window_start_days:
            raise ValueError("window_end_days must be greater than window_start_days.")
        return self


class IncumbentExposureRequest(BaseModel):
    """POST /v1/incumbent-exposure — incumbents ranked by contract value expiring inside the window."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "window_start_days": 30,
                "window_end_days": 180,
                "min_award_amount": 30000000,
                "limit": 10,
                "min_exposure_amount": 100000000,
                "include_top_contracts": True,
            }
        }
    )

    window_start_days: int = Field(30, ge=0, le=365, description=_WINDOW_DESCRIPTIONS["window_start_days"])
    window_end_days: int = Field(180, ge=1, le=730, description=_WINDOW_DESCRIPTIONS["window_end_days"])
    min_award_amount: float = Field(
        30_000_000.0, ge=1_000_000.0, le=1.0e12, description=_WINDOW_DESCRIPTIONS["min_award_amount"]
    )
    awarding_agency: str | None = Field(None, max_length=120, description=_WINDOW_DESCRIPTIONS["awarding_agency"])
    naics_codes: list[str] | None = Field(None, description=_WINDOW_DESCRIPTIONS["naics_codes"])
    limit: int = Field(15, ge=1, le=100, description="Number of incumbents to return (1–100), ranked by exposure value.")
    min_exposure_amount: float | None = Field(
        None, ge=0, description="Optional floor on total expiring value per incumbent (USD)."
    )
    recipient_contains: str | None = Field(
        None, max_length=100, description="Optional case-insensitive substring filter on the incumbent (recipient) name."
    )
    include_top_contracts: bool = Field(True, description="Include the top 3 contracts per incumbent.")

    @field_validator("naics_codes", mode="before")
    @classmethod
    def _v_naics(cls, v: Any) -> list[str] | None:
        return _clean_naics(v)

    @field_validator("awarding_agency")
    @classmethod
    def _v_agency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("recipient_contains")
    @classmethod
    def _v_recipient(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @model_validator(mode="after")
    def _v_window(self) -> "IncumbentExposureRequest":
        if self.window_end_days <= self.window_start_days:
            raise ValueError("window_end_days must be greater than window_start_days.")
        return self
