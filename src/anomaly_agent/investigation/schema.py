"""The insight Claude must return, as a pydantic model and as a strict tool schema."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

DRIVER_CLASSES = ["pricing", "placement", "checkout_ux", "default_selection", "traffic_volume", "unexplained"]


class Hypothesis(BaseModel):
    statement: str
    status: Literal["supported", "refuted", "inconclusive"]
    evidence: str


class Insight(BaseModel):
    incident_id: str
    title: str
    summary: str
    metric: str
    partner: str
    market: str
    channel: str
    current_value: float
    baseline_value: float
    percentage_change: float
    change_start_date: Optional[str]
    driver_class: Literal["pricing", "placement", "checkout_ux", "default_selection", "traffic_volume", "unexplained"]
    likely_reason: Optional[str]
    hypotheses: list[Hypothesis] = Field(min_length=1)
    evidence: list[str] = Field(min_length=2)
    limitations: list[str] = Field(min_length=1)
    source_references: list[str]
    confidence: Literal["High", "Medium", "Low"]


def _s(desc: str) -> dict:
    return {"type": "string", "description": desc}


# JSON schema of the final answer (enforced with structured outputs / --json-schema).
INSIGHT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["incident_id", "title", "summary", "metric", "partner", "market", "channel", "current_value",
                 "baseline_value", "percentage_change", "change_start_date", "driver_class", "likely_reason",
                 "hypotheses", "evidence", "limitations", "source_references", "confidence"],
    "properties": {
        "incident_id": _s("Copied from the incident record."),
        "title": _s("At most 12 words: what changed and where. Never the cause."),
        "summary": _s("At most 3 sentences: what changed, where, since when. No causal claims."),
        "metric": _s("Copied from the incident record."),
        "partner": _s("Copied from the incident record."),
        "market": _s("Copied from the incident record."),
        "channel": _s("Copied from the incident record."),
        "current_value": {"type": "number", "description": "Copied exactly from the incident record."},
        "baseline_value": {"type": "number", "description": "Copied exactly from the incident record."},
        "percentage_change": {"type": "number", "description": "Copied exactly from the incident record."},
        "change_start_date": {"type": ["string", "null"], "description": "Copied from the incident record."},
        "driver_class": {"type": "string", "enum": DRIVER_CLASSES},
        "likely_reason": {"type": ["string", "null"],
                          "description": "One hedged sentence, or null when the evidence is insufficient."},
        "hypotheses": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["statement", "status", "evidence"],
                "properties": {
                    "statement": _s("A possible explanation."),
                    "status": {"type": "string", "enum": ["supported", "refuted", "inconclusive"]},
                    "evidence": _s("The data and/or event that supports or refutes it."),
                },
            },
        },
        "evidence": {"type": "array", "items": {"type": "string"},
                     "description": "Items starting with [Data] (numbers from tools or the evidence pack) or [Context] (a document or event)."},
        "limitations": {"type": "array", "items": {"type": "string"}},
        "source_references": {"type": "array", "items": {"type": "string"},
                              "description": "'<doc_name> v<version>' for documents returned by search_business_docs, or an event id from the evidence pack."},
        "confidence": {"type": "string", "enum": ["High", "Medium", "Low"]},
    },
}
