"""Lint orchestration engine and path discovery."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from prose_lint.config import LintConfig
from prose_lint.models import Finding, LintResult
from prose_lint.parser import parse_document
from prose_lint.rules import (
    check_ai_cliches,
    check_em_dashes,
    check_hedges,
    check_passive_voice,
    check_reading_complexity,
    check_repetitive_openers,
    check_sentence_monotony,
    compute_metrics,
    find_em_dashes,
    find_hedges,
    find_passive_constructions,
)


def lint_text(
    text: str,
    *,
    path: str = "<stdin>",
    config: LintConfig | None = None,
) -> LintResult:
    """Analyze a Markdown or plain-text string and return metrics plus sorted findings."""
    cfg = config or LintConfig()
    doc = parse_document(text, ignore_tables=cfg.ignore_tables)

    em_dashes = find_em_dashes(doc, cfg)
    passive_hits = find_passive_constructions(doc)
    hedge_hits = find_hedges(doc, cfg)
    metrics = compute_metrics(doc, em_dashes, passive_hits, hedge_hits)

    raw_findings: list[Finding] = []
    raw_findings.extend(check_ai_cliches(doc, path, cfg))
    raw_findings.extend(check_em_dashes(doc, path, cfg, em_dashes, metrics))
    raw_findings.extend(check_passive_voice(doc, path, cfg, passive_hits, metrics))
    raw_findings.extend(check_hedges(doc, path, cfg, hedge_hits, metrics))
    raw_findings.extend(check_repetitive_openers(doc, path, cfg))
    raw_findings.extend(check_sentence_monotony(doc, path, cfg, metrics))
    raw_findings.extend(check_reading_complexity(doc, path, cfg, metrics))

    filtered = [f for f in raw_findings if not doc.suppressions.is_suppressed(f.line, f.rule_id)]
    filtered.sort(key=lambda f: (f.line, f.col, f.rule_id, f.message))

    return LintResult(path=path, findings=filtered, metrics=metrics)


def lint_file(file_path: str | Path, *, config: LintConfig | None = None) -> LintResult:
    """Read a UTF-8 file from disk and lint its contents."""
    p = Path(file_path)
    text = p.read_text(encoding="utf-8")
    return lint_text(text, path=str(p), config=config)


def collect_target_files(
    paths: Sequence[str | Path],
    config: LintConfig,
) -> list[Path]:
    """Expand files and directories into a deterministic sorted list of target files."""
    excluded = set(config.exclude_dirs)
    allowed_exts = {ext.lower() for ext in config.extensions}
    discovered: list[Path] = []
    seen: set[Path] = set()

    for raw in paths:
        p = Path(raw)
        if not p.exists():
            raise FileNotFoundError(f"Path not found: {raw}")
        if p.is_file():
            resolved = p.resolve()
            if resolved not in seen:
                seen.add(resolved)
                discovered.append(p)
            continue

        for root, dirs, files in os.walk(p):
            dirs[:] = sorted(d for d in dirs if d not in excluded)
            for fname in sorted(files):
                candidate = Path(root) / fname
                if candidate.suffix.lower() not in allowed_exts:
                    continue
                resolved = candidate.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    discovered.append(candidate)

    return discovered


def lint_paths(
    paths: Sequence[str | Path],
    *,
    config: LintConfig | None = None,
) -> list[LintResult]:
    """Lint one or more files or directories."""
    cfg = config or LintConfig()
    files = collect_target_files(paths, cfg)
    return [lint_file(f, config=cfg) for f in files]
