"""Command-line interface for prose-lint."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from prose_lint import __version__
from prose_lint.config import (
    CONFIG_FILENAME,
    ConfigError,
    LintConfig,
    default_config_template,
    discover_config,
    normalize_rule_id,
)
from prose_lint.engine import lint_paths, lint_text
from prose_lint.models import LintResult, Severity
from prose_lint.reporter import (
    format_check_compact,
    format_check_github,
    format_check_json,
    format_check_table,
    format_metrics_json,
    format_metrics_table,
    format_rules_json,
    format_rules_table,
)
from prose_lint.rules import RULES


def _parse_rule_list(raw_items: Sequence[str] | None) -> set[str]:
    selected: set[str] = set()
    if not raw_items:
        return selected
    for item in raw_items:
        for part in item.split(","):
            token = part.strip()
            if token:
                selected.add(normalize_rule_id(token))
    return selected


def _load_effective_config(args: argparse.Namespace) -> LintConfig:
    config_path: Path | None = None
    if getattr(args, "config", None):
        config_path = Path(args.config)
    elif not getattr(args, "no_config", False):
        start_dir = Path.cwd()
        paths = getattr(args, "paths", None)
        if paths and paths[0] != "-":
            candidate = Path(paths[0])
            if candidate.exists():
                start_dir = candidate.parent if candidate.is_file() else candidate
        config_path = discover_config(start_dir)

    cfg = LintConfig.from_file(config_path) if config_path else LintConfig()

    if getattr(args, "fail_on", None):
        cfg.fail_on = args.fail_on
    if getattr(args, "strict", False):
        cfg.fail_on = "warning"
        cfg.max_em_dashes = 0
    if getattr(args, "max_em_dashes", None) is not None:
        if args.max_em_dashes < 0:
            raise ConfigError("--max-em-dashes must be >= 0.")
        cfg.max_em_dashes = args.max_em_dashes
    if getattr(args, "max_grade", None) is not None:
        if args.max_grade < 1.0:
            raise ConfigError("--max-grade must be >= 1.0.")
        cfg.max_grade_level = args.max_grade

    select_ids = _parse_rule_list(getattr(args, "select", None))
    ignore_ids = _parse_rule_list(getattr(args, "ignore", None))

    if select_ids:
        for spec in RULES:
            if spec.rule_id not in select_ids:
                cfg.rule_severities[spec.rule_id] = None
    for rule_id in ignore_ids:
        cfg.rule_severities[rule_id] = None

    return cfg


def _lint_targets(paths: Sequence[str], cfg: LintConfig) -> list[LintResult]:
    if len(paths) == 1 and paths[0] == "-":
        content = sys.stdin.read()
        return [lint_text(content, path="<stdin>", config=cfg)]
    if "-" in paths:
        raise ConfigError("Cannot mix '-' (stdin) with filesystem paths.")
    return lint_paths(paths, config=cfg)


def _cmd_check(args: argparse.Namespace) -> int:
    cfg = _load_effective_config(args)
    results = _lint_targets(args.paths, cfg)

    if args.format == "json":
        output = format_check_json(results, version=__version__)
    elif args.format == "compact":
        output = format_check_compact(results)
    elif args.format == "github":
        output = format_check_github(results)
    else:
        output = format_check_table(results, include_metrics=not args.no_metrics)

    if output:
        print(output)

    all_severities: list[Severity] = [
        finding.severity for res in results for finding in res.findings
    ]
    return 1 if cfg.should_fail(all_severities) else 0


def _cmd_metrics(args: argparse.Namespace) -> int:
    cfg = _load_effective_config(args)
    results = _lint_targets(args.paths, cfg)
    if args.format == "json":
        print(format_metrics_json(results, version=__version__))
    else:
        print(format_metrics_table(results))
    return 0


def _cmd_rules(args: argparse.Namespace) -> int:
    if args.format == "json":
        print(format_rules_json(RULES))
    else:
        print(format_rules_table(RULES))
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.output)
    if target.exists() and not args.force:
        print(
            f"Error: {target} already exists. Pass --force to overwrite.",
            file=sys.stderr,
        )
        return 2
    target.write_text(default_config_template(), encoding="utf-8")
    print(f"Wrote {target}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argparse parser for prose-lint."""
    parser = argparse.ArgumentParser(
        prog="prose-lint",
        description=(
            "Deterministic technical-writing and editorial linter for Markdown and plain text."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # check
    p_check = subparsers.add_parser(
        "check",
        help="Lint one or more files, directories, or stdin ('-').",
    )
    p_check.add_argument(
        "paths",
        nargs="+",
        help="File paths, directories, or '-' to read from stdin.",
    )
    p_check.add_argument(
        "-f",
        "--format",
        choices=("table", "json", "compact", "github"),
        default="table",
        help="Output format (default: table).",
    )
    p_check.add_argument(
        "-c",
        "--config",
        help=f"Path to TOML configuration file (auto-discovers {CONFIG_FILENAME} if omitted).",
    )
    p_check.add_argument(
        "--no-config",
        action="store_true",
        help="Ignore any .proselint.toml file on disk.",
    )
    p_check.add_argument(
        "--fail-on",
        choices=("error", "warning", "info", "none"),
        help="Minimum severity that causes a non-zero exit code (default: error).",
    )
    p_check.add_argument(
        "--select",
        action="append",
        help="Comma-separated rule IDs or slugs to run exclusively (e.g. PL001,PL002).",
    )
    p_check.add_argument(
        "--ignore",
        action="append",
        help="Comma-separated rule IDs or slugs to disable (e.g. PL007).",
    )
    p_check.add_argument(
        "--max-em-dashes",
        type=int,
        help="Absolute maximum em-dashes allowed per file (0 forbids all em-dashes).",
    )
    p_check.add_argument(
        "--max-grade",
        type=float,
        help="Maximum Flesch-Kincaid grade level before PL007 fires.",
    )
    p_check.add_argument(
        "--strict",
        action="store_true",
        help="Preset: fail on warnings and forbid all em-dashes.",
    )
    p_check.add_argument(
        "--no-metrics",
        action="store_true",
        help="Omit the metrics summary table from table output.",
    )
    p_check.set_defaults(func=_cmd_check)

    # metrics
    p_metrics = subparsers.add_parser(
        "metrics",
        help="Print readability, burstiness, passive-voice, and hedge metrics.",
    )
    p_metrics.add_argument(
        "paths",
        nargs="+",
        help="File paths, directories, or '-' to read from stdin.",
    )
    p_metrics.add_argument(
        "-f",
        "--format",
        choices=("table", "json"),
        default="table",
        help="Output format (default: table).",
    )
    p_metrics.add_argument(
        "-c",
        "--config",
        help="Optional configuration file.",
    )
    p_metrics.add_argument(
        "--no-config",
        action="store_true",
        help="Ignore any .proselint.toml file on disk.",
    )
    p_metrics.set_defaults(func=_cmd_metrics)

    # rules
    p_rules = subparsers.add_parser(
        "rules",
        help="List all built-in lint rules and their default severities.",
    )
    p_rules.add_argument(
        "-f",
        "--format",
        choices=("table", "json"),
        default="table",
        help="Output format (default: table).",
    )
    p_rules.set_defaults(func=_cmd_rules)

    # init
    p_init = subparsers.add_parser(
        "init",
        help=f"Create a starter {CONFIG_FILENAME} configuration file.",
    )
    p_init.add_argument(
        "-o",
        "--output",
        default=CONFIG_FILENAME,
        help=f"Output file path (default: {CONFIG_FILENAME}).",
    )
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Overwrite the target file if it already exists.",
    )
    p_init.set_defaults(func=_cmd_init)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entrypoint for the prose-lint CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ConfigError, FileNotFoundError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
