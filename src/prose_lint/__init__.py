"""prose-lint-style: Deterministic technical-writing and editorial linter."""

from prose_lint.config import ConfigError, LintConfig, default_config_template, discover_config
from prose_lint.engine import collect_target_files, lint_file, lint_paths, lint_text
from prose_lint.models import DocumentMetrics, Finding, LintResult, RuleSpec, Severity
from prose_lint.rules import RULES

__version__ = "0.1.0"

__all__ = [
    "ConfigError",
    "DocumentMetrics",
    "Finding",
    "LintConfig",
    "LintResult",
    "RULES",
    "RuleSpec",
    "Severity",
    "__version__",
    "collect_target_files",
    "default_config_template",
    "discover_config",
    "lint_file",
    "lint_paths",
    "lint_text",
]
