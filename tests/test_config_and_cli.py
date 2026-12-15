"""Tests for TOML configuration, discovery, formatters, and CLI exit codes."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from prose_lint.cli import main
from prose_lint.config import (
    ConfigError,
    LintConfig,
    default_config_template,
    discover_config,
    parse_toml_fallback,
)


def test_pure_python_toml_fallback_parses_default_template() -> None:
    template = default_config_template()
    parsed = parse_toml_fallback(template)
    assert parsed["fail_on"] == "error"
    assert parsed["ignore_tables"] is True
    assert parsed["extensions"] == [".md", ".markdown", ".txt", ".rst"]
    assert parsed["rules"]["PL001"] == "error"
    assert parsed["thresholds"]["max_grade_level"] == 14.0

    cfg = LintConfig.from_dict(parsed)
    assert cfg.fail_on == "error"
    assert cfg.max_grade_level == 14.0


def test_toml_fallback_multiline_array_and_malformed_errors() -> None:
    raw = """
# Comment line
extra_cliches = [
    "circle back",
    "low-hanging fruit",
]
[rules]
ai-cliche = "warning"
PL007 = "off"
"""
    parsed = parse_toml_fallback(raw)
    cfg = LintConfig.from_dict(parsed)
    assert cfg.extra_cliches == ("circle back", "low-hanging fruit")
    assert cfg.is_rule_enabled("PL007") is False
    assert cfg.is_rule_enabled("PL001") is True

    with pytest.raises(ConfigError):
        parse_toml_fallback("broken line without equals\n")

    with pytest.raises(ConfigError):
        LintConfig.from_dict({"rules": {"PL999": "error"}})


def test_config_discovery_walks_up_parent_directories(tmp_path: Path) -> None:
    cfg_file = tmp_path / ".proselint.toml"
    cfg_file.write_text('fail_on = "warning"\n', encoding="utf-8")
    nested = tmp_path / "docs" / "guides"
    nested.mkdir(parents=True)
    doc = nested / "intro.md"
    doc.write_text("Clean sentence here.\n", encoding="utf-8")

    found = discover_config(doc)
    assert found == cfg_file.resolve()


def test_cli_init_and_rules_and_metrics(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = tmp_path / ".proselint.toml"
    rc = main(["init", "--output", str(target)])
    assert rc == 0
    assert target.is_file()

    # Refuses overwrite without --force
    rc_dup = main(["init", "--output", str(target)])
    assert rc_dup == 2

    # Allows overwrite with --force
    rc_force = main(["init", "--output", str(target), "--force"])
    assert rc_force == 0

    # rules JSON
    rc_rules = main(["rules", "--format", "json"])
    assert rc_rules == 0
    rules_out = capsys.readouterr().out
    # Keep only the JSON payload emitted by the rules call
    json_start = rules_out.index("{")
    rules_payload = json.loads(rules_out[json_start:])
    assert len(rules_payload["rules"]) == 7

    # metrics JSON
    sample = tmp_path / "sample.md"
    sample.write_text(
        "Short line. This second sentence adds useful technical context.\n", encoding="utf-8"
    )
    rc_metrics = main(["metrics", str(sample), "--format", "json", "--no-config"])
    assert rc_metrics == 0
    metrics_payload = json.loads(capsys.readouterr().out)
    assert metrics_payload["files"][0]["metrics"]["sentence_count"] == 2


def test_cli_check_formats_and_ci_exit_gates(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = tmp_path / "post.md"
    doc.write_text(
        "We delve into the queue — quickly — right now.\n",
        encoding="utf-8",
    )

    # Default fail-on=error -> fails with exit 1 because PL001 is ERROR.
    rc_json = main(["check", str(doc), "--format", "json", "--no-config"])
    assert rc_json == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"]["error"] == 1
    assert payload["summary"]["warning"] >= 1

    # Ignore PL001 -> only PL002 warning remains -> exit 0 under default fail-on=error.
    rc_warn_pass = main(
        ["check", str(doc), "--ignore", "PL001", "--format", "compact", "--no-config"]
    )
    assert rc_warn_pass == 0
    compact_out = capsys.readouterr().out
    assert "[PL002]" in compact_out

    # Under --fail-on warning -> fails with exit 1.
    rc_warn_fail = main(
        [
            "check",
            str(doc),
            "--ignore",
            "PL001",
            "--fail-on",
            "warning",
            "--format",
            "github",
            "--no-config",
        ]
    )
    assert rc_warn_fail == 1
    gh_out = capsys.readouterr().out
    assert "::warning file=" in gh_out

    # Under --fail-on none -> always exit 0.
    rc_none = main(["check", str(doc), "--fail-on", "none", "--no-config"])
    assert rc_none == 0
    table_out = capsys.readouterr().out
    assert "Summary:" in table_out


def test_cli_stdin_and_directory_exclusions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Stdin check
    monkeypatch.setattr("sys.stdin", io.StringIO("This tool is a game-changer.\n"))
    rc = main(["check", "-", "--format", "json", "--no-config"])
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["files"][0]["path"] == "<stdin>"
    assert payload["summary"]["error"] == 1

    # Directory walk excludes .git and node_modules
    docs_dir = tmp_path / "docs"
    ignored_dir = docs_dir / "node_modules"
    ignored_dir.mkdir(parents=True)
    (docs_dir / "clean.md").write_text("The CLI checks Markdown files cleanly.\n", encoding="utf-8")
    (ignored_dir / "bad.md").write_text("We delve into a tapestry.\n", encoding="utf-8")

    rc_dir = main(["check", str(docs_dir), "--no-config"])
    assert rc_dir == 0


def test_cli_error_exit_code_2_on_missing_path_or_bad_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc_missing = main(["check", str(tmp_path / "does-not-exist.md"), "--no-config"])
    assert rc_missing == 2
    assert "Error:" in capsys.readouterr().err

    bad_cfg = tmp_path / ".proselint.toml"
    bad_cfg.write_text("fail_on = 'invalid-mode'\n", encoding="utf-8")
    doc = tmp_path / "ok.md"
    doc.write_text("Valid prose.\n", encoding="utf-8")
    rc_cfg = main(["check", str(doc), "--config", str(bad_cfg)])
    assert rc_cfg == 2
    assert "Error:" in capsys.readouterr().err
