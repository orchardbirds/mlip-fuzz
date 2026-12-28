"""Structured data models for fuzzing findings and audit reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Finding:
    """A single test outcome (pass, warn, fail, or error) for one check."""

    oracle: str
    check: str
    model: str
    structure: str
    status: str  # "PASS" | "WARN" | "FAIL" | "ERROR"
    metric_name: str
    metric_value: float | None
    threshold: float | None
    units: str
    details: dict[str, Any] = field(default_factory=dict)
    reproducer_file: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AuditReport:
    """Full audit report aggregating findings across models and oracles."""

    timestamp: str
    seed: int
    models: list[str]
    oracles: list[str]
    findings: list[Finding] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def summary_counts(self) -> dict[str, int]:
        counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "ERROR": 0}
        for f in self.findings:
            counts[f.status] = counts.get(f.status, 0) + 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "seed": self.seed,
            "models": self.models,
            "oracles": self.oracles,
            "summary": self.summary_counts(),
            "metadata": self.metadata,
            "findings": [f.to_dict() for f in self.findings],
        }
