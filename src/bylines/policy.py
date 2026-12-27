"""Verification policy, loaded from TOML (stdlib tomllib, no dependencies)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .events import parse_ts


@dataclass
class Policy:
    opens: datetime | None = None
    closes: datetime | None = None
    include: list[str] = field(default_factory=lambda: ["**/*"])
    exclude: list[str] = field(default_factory=list)
    authored_min: float = 0.30
    unwritten_max: float = 0.40
    revised_min_files: int = 1
    revised_min_ops: int = 2
    unexplained: str = "fail"           # fail | warn
    declared: list[str] = field(default_factory=list)  # coverage manifest
    # REVIEW-tier thresholds (round 4).  REVIEW flags named lines/files
    # for a human instead of failing indistinguishable record shapes.
    review_unknown_min_lines: int = 3
    review_unknown_min_pct: float = 0.01
    review_external_max: float = 0.10
    review_unwritten_min: float = 0.20
    review_revised_ratio_min: float = 0.50

    @classmethod
    def load(cls, path: str | Path | None) -> "Policy":
        if path is None:
            return cls()
        with Path(path).open("rb") as fh:
            raw = tomllib.load(fh)
        pol = cls()
        window = raw.get("window", {})
        if window.get("opens"):
            pol.opens = parse_ts(str(window["opens"]))
        if window.get("closes"):
            pol.closes = parse_ts(str(window["closes"]))
        counted = raw.get("counted", {})
        if counted.get("include"):
            pol.include = [str(x) for x in counted["include"]]
        if counted.get("exclude"):
            pol.exclude = [str(x) for x in counted["exclude"]]
        repro = raw.get("reproduces", {})
        pol.authored_min = float(repro.get("authored_min", pol.authored_min))
        pol.unwritten_max = float(repro.get("unwritten_max", pol.unwritten_max))
        revised = raw.get("revised", {})
        pol.revised_min_files = int(revised.get("min_files", pol.revised_min_files))
        pol.revised_min_ops = int(revised.get("min_ops", pol.revised_min_ops))
        review = raw.get("review", {})
        pol.review_unknown_min_lines = int(review.get(
            "unknown_min_lines", pol.review_unknown_min_lines))
        pol.review_unknown_min_pct = float(review.get(
            "unknown_min_pct", pol.review_unknown_min_pct))
        pol.review_external_max = float(review.get(
            "external_max", pol.review_external_max))
        pol.review_unwritten_min = float(review.get(
            "unwritten_min", pol.review_unwritten_min))
        pol.review_revised_ratio_min = float(review.get(
            "revised_ratio_min", pol.review_revised_ratio_min))
        coverage = raw.get("coverage", {})
        pol.unexplained = str(coverage.get("unexplained", pol.unexplained))
        if coverage.get("declared"):
            pol.declared = [str(x) for x in coverage["declared"]]
        return pol

    def as_dict(self) -> dict:
        return {
            "window": {
                "opens": self.opens.isoformat() if self.opens else None,
                "closes": self.closes.isoformat() if self.closes else None,
            },
            "counted": {"include": self.include, "exclude": self.exclude},
            "reproduces": {
                "authored_min": self.authored_min,
                "unwritten_max": self.unwritten_max,
            },
            "revised": {
                "min_files": self.revised_min_files,
                "min_ops": self.revised_min_ops,
            },
            "coverage": {
                "unexplained": self.unexplained,
                "declared": self.declared,
            },
            "review": {
                "unknown_min_lines": self.review_unknown_min_lines,
                "unknown_min_pct": self.review_unknown_min_pct,
                "external_max": self.review_external_max,
                "unwritten_min": self.review_unwritten_min,
                "revised_ratio_min": self.review_revised_ratio_min,
            },
        }
