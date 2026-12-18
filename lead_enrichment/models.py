"""Evidence-backed extraction and the public result format."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Evidence(StrictModel):
    url: str
    quote: str


class Claim(StrictModel):
    value: str
    evidence: Evidence


class Leader(StrictModel):
    name: str
    title: str
    linkedin_url: str | None
    evidence: Evidence


class Intelligence(StrictModel):
    company_overview: Claim | None
    target_audience: Claim | None
    contact_points: list[Claim]
    leadership: list[Leader]


class Issue(StrictModel):
    url: str | None
    code: str
    detail: str


class Usage(StrictModel):
    model: str
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    estimated_cost_usd: float | None


class Result(StrictModel):
    domain: str
    status: Literal["ok", "partial", "failed"]
    intelligence: Intelligence | None
    data_confidence_score: float
    source_urls: list[str]
    issues: list[Issue]
    usage: Usage | None
