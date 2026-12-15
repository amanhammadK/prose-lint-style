"""Core data models for prose-lint-style."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    """Severity level for a lint finding."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"

    @property
    def rank(self) -> int:
        if self is Severity.INFO:
            return 1
        if self is Severity.WARNING:
            return 2
        return 3

    @classmethod
    def parse(cls, value: str) -> Severity:
        normalized = value.strip().lower()
        for member in cls:
            if member.value == normalized:
                return member
        raise ValueError(f"Unknown severity '{value}'. Expected one of: info, warning, error.")


@dataclass(frozen=True)
class RuleSpec:
    """Metadata describing a built-in lint rule."""

    rule_id: str
    slug: str
    default_severity: Severity
    summary: str
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.rule_id,
            "slug": self.slug,
            "default_severity": self.default_severity.value,
            "summary": self.summary,
            "description": self.description,
        }


@dataclass(frozen=True)
class Finding:
    """A single editorial lint diagnostic."""

    rule_id: str
    slug: str
    severity: Severity
    message: str
    path: str
    line: int
    col: int
    end_col: int | None = None
    excerpt: str = ""
    suggestion: str = ""

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "rule_id": self.rule_id,
            "slug": self.slug,
            "severity": self.severity.value,
            "message": self.message,
            "path": self.path,
            "line": self.line,
            "col": self.col,
        }
        if self.end_col is not None:
            data["end_col"] = self.end_col
        if self.excerpt:
            data["excerpt"] = self.excerpt
        if self.suggestion:
            data["suggestion"] = self.suggestion
        return data


@dataclass(frozen=True)
class WordToken:
    """A word token with exact source position."""

    text: str
    lower: str
    start: int
    end: int
    line: int
    col: int


@dataclass(frozen=True)
class SentenceInfo:
    """A parsed prose sentence with source coordinates and lexical stats."""

    text: str
    start: int
    end: int
    line: int
    col: int
    paragraph_index: int
    words: tuple[WordToken, ...]
    syllable_count: int

    @property
    def word_count(self) -> int:
        return len(self.words)


@dataclass(frozen=True)
class DocumentMetrics:
    """Quantitative editorial and readability metrics for a document."""

    word_count: int = 0
    sentence_count: int = 0
    paragraph_count: int = 0
    syllable_count: int = 0
    em_dash_count: int = 0
    em_dashes_per_1k_words: float = 0.0
    passive_sentence_count: int = 0
    passive_sentence_ratio: float = 0.0
    hedge_count: int = 0
    hedge_ratio: float = 0.0
    avg_sentence_words: float = 0.0
    sentence_length_stdev: float = 0.0
    sentence_length_cv: float = 0.0
    burstiness: float = 0.0
    flesch_kincaid_grade: float = 0.0
    flesch_reading_ease: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "word_count": self.word_count,
            "sentence_count": self.sentence_count,
            "paragraph_count": self.paragraph_count,
            "syllable_count": self.syllable_count,
            "em_dash_count": self.em_dash_count,
            "em_dashes_per_1k_words": round(self.em_dashes_per_1k_words, 2),
            "passive_sentence_count": self.passive_sentence_count,
            "passive_sentence_ratio": round(self.passive_sentence_ratio, 4),
            "hedge_count": self.hedge_count,
            "hedge_ratio": round(self.hedge_ratio, 4),
            "avg_sentence_words": round(self.avg_sentence_words, 2),
            "sentence_length_stdev": round(self.sentence_length_stdev, 2),
            "sentence_length_cv": round(self.sentence_length_cv, 3),
            "burstiness": round(self.burstiness, 3),
            "flesch_kincaid_grade": round(self.flesch_kincaid_grade, 2),
            "flesch_reading_ease": round(self.flesch_reading_ease, 2),
        }


@dataclass
class LintResult:
    """Complete lint result for a single document."""

    path: str
    findings: list[Finding] = field(default_factory=list)
    metrics: DocumentMetrics = field(default_factory=DocumentMetrics)

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity is Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity is Severity.WARNING)

    @property
    def info_count(self) -> int:
        return sum(1 for f in self.findings if f.severity is Severity.INFO)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "counts": {
                "total": len(self.findings),
                "error": self.error_count,
                "warning": self.warning_count,
                "info": self.info_count,
            },
            "metrics": self.metrics.to_dict(),
            "findings": [f.to_dict() for f in self.findings],
        }
