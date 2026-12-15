"""Configuration loading and .proselint.toml parser (Python 3.10+ stdlib only)."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from prose_lint.models import Severity

try:
    import tomllib as _stdlib_tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    _stdlib_tomllib = None

CONFIG_FILENAME = ".proselint.toml"

DEFAULT_EXTENSIONS: tuple[str, ...] = (".md", ".markdown", ".txt", ".rst")
DEFAULT_EXCLUDE_DIRS: tuple[str, ...] = (
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
)

RULE_ID_ALIASES: dict[str, str] = {
    "PL001": "PL001",
    "AI-CLICHE": "PL001",
    "AI_CLICHE": "PL001",
    "PL002": "PL002",
    "EM-DASH-OVERUSE": "PL002",
    "EM_DASH_OVERUSE": "PL002",
    "PL003": "PL003",
    "PASSIVE-VOICE-CLUSTER": "PL003",
    "PASSIVE_VOICE_CLUSTER": "PL003",
    "PL004": "PL004",
    "HEDGE-WORD-BLOAT": "PL004",
    "HEDGE_WORD_BLOAT": "PL004",
    "PL005": "PL005",
    "REPETITIVE-OPENER": "PL005",
    "REPETITIVE_OPENER": "PL005",
    "PL006": "PL006",
    "SENTENCE-MONOTONY": "PL006",
    "SENTENCE_MONOTONY": "PL006",
    "PL007": "PL007",
    "READING-COMPLEXITY": "PL007",
    "READING_COMPLEXITY": "PL007",
}


class ConfigError(ValueError):
    """Raised when a .proselint.toml file is malformed or invalid."""


def normalize_rule_id(raw: str) -> str:
    """Resolve a rule ID or slug (case-insensitive) to its canonical PLxxx ID."""
    key = raw.strip().upper()
    if key in RULE_ID_ALIASES:
        return RULE_ID_ALIASES[key]
    known = ", ".join(sorted({v for v in RULE_ID_ALIASES.values()}))
    raise ConfigError(f"Unknown rule '{raw}'. Known rule IDs: {known}.")


def _strip_toml_comment(line: str) -> str:
    """Strip an unquoted '#' comment from a TOML line."""
    in_double = False
    in_single = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "'" and not in_double:
            in_single = not in_single
        elif ch == "#" and not in_double and not in_single:
            return line[:idx]
    return line


def _parse_toml_scalar(raw: str) -> Any:
    """Parse a TOML value literal (string, bool, int, float, or array of scalars)."""
    val = raw.strip()
    if not val:
        raise ConfigError("Empty TOML value.")
    if val == "true":
        return True
    if val == "false":
        return False
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        if val.startswith("'"):
            return val[1:-1]
        try:
            parsed = ast.literal_eval(val)
        except (SyntaxError, ValueError) as exc:
            raise ConfigError(f"Invalid TOML string literal: {val}") from exc
        if not isinstance(parsed, str):
            raise ConfigError(f"Invalid TOML string literal: {val}")
        return parsed
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        items: list[Any] = []
        buf: list[str] = []
        in_double = False
        in_single = False
        escaped = False
        depth = 0
        for ch in inner:
            if escaped:
                buf.append(ch)
                escaped = False
                continue
            if ch == "\\" and in_double:
                buf.append(ch)
                escaped = True
                continue
            if ch == '"' and not in_single:
                in_double = not in_double
                buf.append(ch)
            elif ch == "'" and not in_double:
                in_single = not in_single
                buf.append(ch)
            elif ch == "[" and not in_double and not in_single:
                depth += 1
                buf.append(ch)
            elif ch == "]" and not in_double and not in_single:
                depth -= 1
                buf.append(ch)
            elif ch == "," and not in_double and not in_single and depth == 0:
                token = "".join(buf).strip()
                if token:
                    items.append(_parse_toml_scalar(token))
                buf = []
            else:
                buf.append(ch)
        trailing = "".join(buf).strip()
        if trailing:
            items.append(_parse_toml_scalar(trailing))
        return items

    numeric = val.replace("_", "")
    if re.fullmatch(r"[+-]?\d+", numeric):
        return int(numeric)
    if re.fullmatch(r"[+-]?(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?|[+-]?\d+[eE][+-]?\d+", numeric):
        return float(numeric)
    raise ConfigError(f"Unsupported or invalid TOML value: {val}")


def parse_toml_fallback(text: str) -> dict[str, Any]:
    """Pure-Python TOML parser for Python 3.10 compatibility."""
    root: dict[str, Any] = {}
    current_table = root
    lines = text.splitlines()
    idx = 0

    while idx < len(lines):
        raw_line = _strip_toml_comment(lines[idx]).strip()
        idx += 1
        if not raw_line:
            continue

        if raw_line.startswith("[") and raw_line.endswith("]"):
            if raw_line.startswith("[["):
                raise ConfigError("Array-of-tables syntax is not supported in .proselint.toml.")
            section_path = [
                part.strip().strip('"').strip("'") for part in raw_line[1:-1].split(".")
            ]
            if not all(section_path):
                raise ConfigError(f"Invalid TOML table header: {raw_line}")
            target = root
            for part in section_path:
                existing = target.get(part)
                if existing is None:
                    existing = {}
                    target[part] = existing
                elif not isinstance(existing, dict):
                    raise ConfigError(f"TOML key conflict on table '{part}'.")
                target = existing
            current_table = target
            continue

        if "=" not in raw_line:
            raise ConfigError(f"Invalid TOML syntax on line {idx}: {raw_line}")

        key_raw, val_raw = raw_line.split("=", 1)
        key = key_raw.strip().strip('"').strip("'")
        val_str = val_raw.strip()

        # Accumulate multi-line arrays until brackets balance.
        if val_str.startswith("[") and not val_str.endswith("]"):
            parts = [val_str]
            while idx < len(lines):
                next_line = _strip_toml_comment(lines[idx]).strip()
                idx += 1
                if next_line:
                    parts.append(next_line)
                joined = " ".join(parts)
                if joined.endswith("]"):
                    val_str = joined
                    break
            else:
                raise ConfigError(f"Unterminated TOML array for key '{key}'.")

        current_table[key] = _parse_toml_scalar(val_str)

    return root


def parse_toml(text: str) -> dict[str, Any]:
    """Parse TOML text using stdlib tomllib on 3.11+ or pure-Python fallback on 3.10."""
    if _stdlib_tomllib is not None:
        try:
            data = _stdlib_tomllib.loads(text)
        except Exception as exc:
            raise ConfigError(f"Malformed TOML: {exc}") from exc
        if not isinstance(data, dict):
            raise ConfigError("TOML root must be a table.")
        return data
    return parse_toml_fallback(text)


@dataclass
class LintConfig:
    """Configuration controlling rule selection, severities, and editorial thresholds."""

    fail_on: str = "error"  # "error", "warning", "info", or "none"
    ignore_tables: bool = True
    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS
    exclude_dirs: tuple[str, ...] = DEFAULT_EXCLUDE_DIRS

    # Rule enablement and severity overrides: rule_id -> Severity | None (None means disabled)
    rule_severities: dict[str, Severity | None] = field(default_factory=dict)

    # PL001: AI-cliche phrases
    extra_cliches: tuple[str, ...] = ()
    allow_phrases: tuple[str, ...] = ()

    # PL002: Em-dash overuse
    max_em_dashes: int | None = None  # Absolute cap per document when set (0 = forbid all)
    max_em_dashes_per_1k_words: float = 2.0
    max_em_dashes_per_sentence: int = 1
    treat_double_hyphen_as_em_dash: bool = True

    # PL003: Passive-voice clusters
    passive_cluster_min: int = 2
    max_passive_ratio: float = 0.25
    min_sentences_for_passive_ratio: int = 4

    # PL004: Hedge-word bloat
    max_hedge_ratio: float = 0.03
    max_hedges_per_sentence: int = 2
    min_words_for_hedge_ratio: int = 30
    extra_hedges: tuple[str, ...] = ()

    # PL005: Repetitive sentence openers
    max_consecutive_openers: int = 2
    max_opener_share: float = 0.45
    min_paragraph_sentences_for_opener_share: int = 5

    # PL006: Sentence-length monotony / flat burstiness
    min_sentences_for_variance: int = 5
    min_sentence_cv: float = 0.25
    monotony_window_size: int = 5
    monotony_max_band: int = 3

    # PL007: Reading-grade complexity & long sentences
    max_grade_level: float = 14.0
    min_grade_level: float | None = None
    min_words_for_grade: int = 40
    max_sentence_words: int = 35

    def is_rule_enabled(self, rule_id: str) -> bool:
        canonical = normalize_rule_id(rule_id)
        if canonical in self.rule_severities:
            return self.rule_severities[canonical] is not None
        return True

    def severity_for(self, rule_id: str, default: Severity) -> Severity | None:
        canonical = normalize_rule_id(rule_id)
        if canonical in self.rule_severities:
            return self.rule_severities[canonical]
        return default

    def should_fail(self, findings_severities: list[Severity]) -> bool:
        mode = self.fail_on.strip().lower()
        if mode == "none":
            return False
        threshold = Severity.parse(mode).rank
        return any(sev.rank >= threshold for sev in findings_severities)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> LintConfig:
        """Build a validated LintConfig from parsed TOML data."""
        cfg = cls()

        # Support either top-level keys or nested [prose_lint] table.
        base: dict[str, Any] = {}
        if "prose_lint" in raw and isinstance(raw["prose_lint"], dict):
            base.update(raw["prose_lint"])
        for k, v in raw.items():
            if k not in {"prose_lint", "rules", "thresholds"}:
                base[k] = v

        if "fail_on" in base:
            fail_on = str(base["fail_on"]).strip().lower()
            if fail_on not in {"error", "warning", "info", "none"}:
                raise ConfigError(
                    f"Invalid fail_on '{fail_on}'. Expected one of: error, warning, info, none."
                )
            cfg.fail_on = fail_on

        if "ignore_tables" in base:
            cfg.ignore_tables = _as_bool(base["ignore_tables"], "ignore_tables")
        if "extensions" in base:
            exts = _as_str_tuple(base["extensions"], "extensions")
            cfg.extensions = tuple(e if e.startswith(".") else f".{e}" for e in exts)
        if "exclude_dirs" in base:
            cfg.exclude_dirs = _as_str_tuple(base["exclude_dirs"], "exclude_dirs")
        if "extra_cliches" in base:
            cfg.extra_cliches = _as_str_tuple(base["extra_cliches"], "extra_cliches")
        if "allow_phrases" in base:
            cfg.allow_phrases = _as_str_tuple(base["allow_phrases"], "allow_phrases")
        if "extra_hedges" in base:
            cfg.extra_hedges = _as_str_tuple(base["extra_hedges"], "extra_hedges")

        # Handle [rules] section (also support prose_lint.rules)
        rules_section: dict[str, Any] = {}
        if isinstance(raw.get("prose_lint"), dict) and isinstance(
            raw["prose_lint"].get("rules"), dict
        ):
            rules_section.update(raw["prose_lint"]["rules"])
        if isinstance(raw.get("rules"), dict):
            rules_section.update(raw["rules"])

        for rule_key, setting in rules_section.items():
            canonical = normalize_rule_id(rule_key)
            if isinstance(setting, bool):
                if not setting:
                    cfg.rule_severities[canonical] = None
                continue
            if isinstance(setting, str):
                norm = setting.strip().lower()
                if norm in {"off", "disable", "disabled", "false", "ignore"}:
                    cfg.rule_severities[canonical] = None
                else:
                    cfg.rule_severities[canonical] = Severity.parse(norm)
                continue
            raise ConfigError(
                f"Invalid setting for rule '{rule_key}': "
                "expected bool or 'off'/'info'/'warning'/'error'."
            )

        # Handle [thresholds] section (also support prose_lint.thresholds and top-level)
        thresholds: dict[str, Any] = {}
        if isinstance(raw.get("prose_lint"), dict) and isinstance(
            raw["prose_lint"].get("thresholds"), dict
        ):
            thresholds.update(raw["prose_lint"]["thresholds"])
        if isinstance(raw.get("thresholds"), dict):
            thresholds.update(raw["thresholds"])

        # Allow threshold keys either under [thresholds] or directly in base
        for key in (
            "max_em_dashes",
            "max_em_dashes_per_1k_words",
            "max_em_dashes_per_sentence",
            "treat_double_hyphen_as_em_dash",
            "passive_cluster_min",
            "max_passive_ratio",
            "min_sentences_for_passive_ratio",
            "max_hedge_ratio",
            "max_hedges_per_sentence",
            "min_words_for_hedge_ratio",
            "max_consecutive_openers",
            "max_opener_share",
            "min_paragraph_sentences_for_opener_share",
            "min_sentences_for_variance",
            "min_sentence_cv",
            "monotony_window_size",
            "monotony_max_band",
            "max_grade_level",
            "min_grade_level",
            "min_words_for_grade",
            "max_sentence_words",
        ):
            if key in base and key not in thresholds:
                thresholds[key] = base[key]

        _apply_thresholds(cfg, thresholds)
        return cfg

    @classmethod
    def from_file(cls, path: Path) -> LintConfig:
        """Load configuration from a TOML file."""
        if not path.is_file():
            raise ConfigError(f"Configuration file not found: {path}")
        text = path.read_text(encoding="utf-8")
        data = parse_toml(text)
        return cls.from_dict(data)


def _as_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"Option '{name}' must be a boolean.")
    return value


def _as_int(value: Any, name: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"Option '{name}' must be an integer.")
    if value < minimum:
        raise ConfigError(f"Option '{name}' must be >= {minimum}.")
    return value


def _as_float(value: Any, name: str, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"Option '{name}' must be a number.")
    result = float(value)
    if result < minimum:
        raise ConfigError(f"Option '{name}' must be >= {minimum}.")
    return result


def _as_str_tuple(value: Any, name: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"Option '{name}' must be a list of strings.")
    return tuple(item.strip() for item in value if item.strip())


def _apply_thresholds(cfg: LintConfig, t: dict[str, Any]) -> None:
    if "max_em_dashes" in t:
        cfg.max_em_dashes = _as_int(t["max_em_dashes"], "max_em_dashes", minimum=0)
    if "max_em_dashes_per_1k_words" in t:
        cfg.max_em_dashes_per_1k_words = _as_float(
            t["max_em_dashes_per_1k_words"], "max_em_dashes_per_1k_words", minimum=0.0
        )
    if "max_em_dashes_per_sentence" in t:
        cfg.max_em_dashes_per_sentence = _as_int(
            t["max_em_dashes_per_sentence"], "max_em_dashes_per_sentence", minimum=0
        )
    if "treat_double_hyphen_as_em_dash" in t:
        cfg.treat_double_hyphen_as_em_dash = _as_bool(
            t["treat_double_hyphen_as_em_dash"], "treat_double_hyphen_as_em_dash"
        )
    if "passive_cluster_min" in t:
        cfg.passive_cluster_min = _as_int(
            t["passive_cluster_min"], "passive_cluster_min", minimum=1
        )
    if "max_passive_ratio" in t:
        cfg.max_passive_ratio = _as_float(t["max_passive_ratio"], "max_passive_ratio", minimum=0.0)
    if "min_sentences_for_passive_ratio" in t:
        cfg.min_sentences_for_passive_ratio = _as_int(
            t["min_sentences_for_passive_ratio"], "min_sentences_for_passive_ratio", minimum=1
        )
    if "max_hedge_ratio" in t:
        cfg.max_hedge_ratio = _as_float(t["max_hedge_ratio"], "max_hedge_ratio", minimum=0.0)
    if "max_hedges_per_sentence" in t:
        cfg.max_hedges_per_sentence = _as_int(
            t["max_hedges_per_sentence"], "max_hedges_per_sentence", minimum=1
        )
    if "min_words_for_hedge_ratio" in t:
        cfg.min_words_for_hedge_ratio = _as_int(
            t["min_words_for_hedge_ratio"], "min_words_for_hedge_ratio", minimum=1
        )
    if "max_consecutive_openers" in t:
        cfg.max_consecutive_openers = _as_int(
            t["max_consecutive_openers"], "max_consecutive_openers", minimum=1
        )
    if "max_opener_share" in t:
        cfg.max_opener_share = _as_float(t["max_opener_share"], "max_opener_share", minimum=0.0)
    if "min_paragraph_sentences_for_opener_share" in t:
        cfg.min_paragraph_sentences_for_opener_share = _as_int(
            t["min_paragraph_sentences_for_opener_share"],
            "min_paragraph_sentences_for_opener_share",
            minimum=2,
        )
    if "min_sentences_for_variance" in t:
        cfg.min_sentences_for_variance = _as_int(
            t["min_sentences_for_variance"], "min_sentences_for_variance", minimum=2
        )
    if "min_sentence_cv" in t:
        cfg.min_sentence_cv = _as_float(t["min_sentence_cv"], "min_sentence_cv", minimum=0.0)
    if "monotony_window_size" in t:
        cfg.monotony_window_size = _as_int(
            t["monotony_window_size"], "monotony_window_size", minimum=3
        )
    if "monotony_max_band" in t:
        cfg.monotony_max_band = _as_int(t["monotony_max_band"], "monotony_max_band", minimum=0)
    if "max_grade_level" in t:
        cfg.max_grade_level = _as_float(t["max_grade_level"], "max_grade_level", minimum=1.0)
    if "min_grade_level" in t:
        cfg.min_grade_level = _as_float(t["min_grade_level"], "min_grade_level", minimum=0.0)
    if "min_words_for_grade" in t:
        cfg.min_words_for_grade = _as_int(
            t["min_words_for_grade"], "min_words_for_grade", minimum=5
        )
    if "max_sentence_words" in t:
        cfg.max_sentence_words = _as_int(t["max_sentence_words"], "max_sentence_words", minimum=5)


def discover_config(start_dir: Path | None = None) -> Path | None:
    """Walk upward from start_dir looking for a .proselint.toml file."""
    current = (start_dir or Path.cwd()).resolve()
    if current.is_file():
        current = current.parent
    for directory in (current, *current.parents):
        candidate = directory / CONFIG_FILENAME
        if candidate.is_file():
            return candidate
    return None


def default_config_template() -> str:
    """Return a clean, commented starter .proselint.toml file."""
    return """# prose-lint-style configuration
# Place this file in your project root as .proselint.toml.

fail_on = "error"  # error | warning | info | none
ignore_tables = true
extensions = [".md", ".markdown", ".txt", ".rst"]
extra_cliches = []
allow_phrases = []
extra_hedges = []

[rules]
# Set any rule to "error", "warning", "info", or "off".
PL001 = "error"    # ai-cliche
PL002 = "warning"  # em-dash-overuse
PL003 = "warning"  # passive-voice-cluster
PL004 = "warning"  # hedge-word-bloat
PL005 = "warning"  # repetitive-opener
PL006 = "warning"  # sentence-monotony
PL007 = "info"     # reading-complexity

[thresholds]
max_em_dashes_per_1k_words = 2.0
max_em_dashes_per_sentence = 1
treat_double_hyphen_as_em_dash = true

passive_cluster_min = 2
max_passive_ratio = 0.25

max_hedge_ratio = 0.03
max_hedges_per_sentence = 2

max_consecutive_openers = 2
max_opener_share = 0.45

min_sentences_for_variance = 5
min_sentence_cv = 0.25
monotony_window_size = 5
monotony_max_band = 3

max_grade_level = 14.0
max_sentence_words = 35
"""
