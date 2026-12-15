"""Output formatters for table, JSON, compact, and GitHub Actions annotations."""

from __future__ import annotations

import json
from collections.abc import Sequence

from prose_lint.models import LintResult, RuleSpec, Severity


def _render_ascii_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Render a clean, aligned plain-ASCII table."""
    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    def _fmt_row(vals: Sequence[str]) -> str:
        return " | ".join(vals[i].ljust(widths[i]) for i in range(len(headers)))

    sep = "-+-".join("-" * w for w in widths)
    lines = [_fmt_row(headers), sep]
    for row in rows:
        lines.append(_fmt_row(row))
    return "\n".join(lines)


def format_check_table(results: Sequence[LintResult], *, include_metrics: bool = True) -> str:
    """Render findings and optional document metrics as readable terminal tables."""
    sections: list[str] = []

    rows: list[list[str]] = []
    for res in results:
        for finding in res.findings:
            loc = f"{finding.line}:{finding.col}"
            rows.append(
                [
                    res.path,
                    loc,
                    finding.rule_id,
                    finding.severity.value.upper(),
                    finding.message,
                ]
            )

    if rows:
        sections.append(_render_ascii_table(["FILE", "LOC", "RULE", "SEV", "MESSAGE"], rows))
    else:
        sections.append("No editorial issues found.")

    if include_metrics and results:
        metric_rows = [
            [
                res.path,
                str(res.metrics.word_count),
                str(res.metrics.sentence_count),
                f"{res.metrics.flesch_kincaid_grade:.1f}",
                f"{res.metrics.avg_sentence_words:.1f}",
                f"{res.metrics.sentence_length_cv:.2f}",
                f"{res.metrics.passive_sentence_ratio * 100:.0f}%",
                f"{res.metrics.hedge_ratio * 100:.1f}%",
                str(res.metrics.em_dash_count),
            ]
            for res in results
        ]
        sections.append(
            _render_ascii_table(
                [
                    "FILE",
                    "WORDS",
                    "SENTS",
                    "FK_GRADE",
                    "AVG_W",
                    "CV",
                    "PASSIVE",
                    "HEDGES",
                    "EM_DASH",
                ],
                metric_rows,
            )
        )

    total_errors = sum(r.error_count for r in results)
    total_warnings = sum(r.warning_count for r in results)
    total_info = sum(r.info_count for r in results)
    total = total_errors + total_warnings + total_info
    sections.append(
        f"Summary: {len(results)} file(s), {total} finding(s) "
        f"({total_errors} error, {total_warnings} warning, {total_info} info)."
    )
    return "\n\n".join(sections)


def format_check_compact(results: Sequence[LintResult]) -> str:
    """Render findings in single-line compiler-style format."""
    lines: list[str] = []
    for res in results:
        for f in res.findings:
            lines.append(
                f"{res.path}:{f.line}:{f.col}: [{f.rule_id}] ({f.severity.value}) {f.message}"
            )
    return "\n".join(lines)


def format_check_github(results: Sequence[LintResult]) -> str:
    """Render findings as GitHub Actions workflow commands."""
    lines: list[str] = []
    for res in results:
        for f in res.findings:
            level = (
                "error"
                if f.severity is Severity.ERROR
                else ("warning" if f.severity is Severity.WARNING else "notice")
            )
            msg = f.message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            lines.append(
                f"::{level} file={res.path},line={f.line},col={f.col},"
                f"title={f.rule_id} ({f.slug})::{msg}"
            )
    return "\n".join(lines)


def format_check_json(results: Sequence[LintResult], *, version: str) -> str:
    """Render full lint output as deterministic indented JSON."""
    total_errors = sum(r.error_count for r in results)
    total_warnings = sum(r.warning_count for r in results)
    total_info = sum(r.info_count for r in results)
    payload = {
        "tool": "prose-lint",
        "version": version,
        "summary": {
            "files": len(results),
            "total": total_errors + total_warnings + total_info,
            "error": total_errors,
            "warning": total_warnings,
            "info": total_info,
        },
        "files": [r.to_dict() for r in results],
    }
    return json.dumps(payload, indent=2)


def format_metrics_table(results: Sequence[LintResult]) -> str:
    """Render document readability and rhythm metrics as an ASCII table."""
    rows = [
        [
            res.path,
            str(res.metrics.word_count),
            str(res.metrics.sentence_count),
            f"{res.metrics.flesch_kincaid_grade:.2f}",
            f"{res.metrics.flesch_reading_ease:.1f}",
            f"{res.metrics.avg_sentence_words:.1f}",
            f"{res.metrics.sentence_length_stdev:.1f}",
            f"{res.metrics.sentence_length_cv:.2f}",
            f"{res.metrics.burstiness:.2f}",
            f"{res.metrics.passive_sentence_ratio * 100:.0f}%",
            f"{res.metrics.hedge_ratio * 100:.1f}%",
            str(res.metrics.em_dash_count),
        ]
        for res in results
    ]
    return _render_ascii_table(
        [
            "FILE",
            "WORDS",
            "SENTS",
            "FK_GRADE",
            "EASE",
            "AVG_W",
            "SD_W",
            "CV",
            "BURST",
            "PASSIVE",
            "HEDGES",
            "EM_DASH",
        ],
        rows,
    )


def format_metrics_json(results: Sequence[LintResult], *, version: str) -> str:
    """Render document metrics as JSON."""
    payload = {
        "tool": "prose-lint",
        "version": version,
        "files": [{"path": r.path, "metrics": r.metrics.to_dict()} for r in results],
    }
    return json.dumps(payload, indent=2)


def format_rules_table(rules: Sequence[RuleSpec]) -> str:
    """Render built-in rule catalog as an ASCII table."""
    rows = [
        [spec.rule_id, spec.slug, spec.default_severity.value.upper(), spec.summary]
        for spec in rules
    ]
    return _render_ascii_table(["ID", "SLUG", "DEFAULT", "SUMMARY"], rows)


def format_rules_json(rules: Sequence[RuleSpec]) -> str:
    """Render built-in rule catalog as JSON."""
    return json.dumps({"rules": [spec.to_dict() for spec in rules]}, indent=2)
