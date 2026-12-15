"""Tests for Markdown/plain-text parsing, offset mapping, syllables, and suppressions."""

from __future__ import annotations

from prose_lint.config import LintConfig
from prose_lint.engine import lint_text
from prose_lint.parser import count_syllables, parse_document


def test_markdown_masking_preserves_exact_line_and_column() -> None:
    text = (
        "---\n"
        "title: Ignore delve in frontmatter\n"
        "---\n"
        "\n"
        "```python\n"
        "# delve into this code block\n"
        "x = 'tapestry'\n"
        "```\n"
        "\n"
        "Use `delve into` inline safely.\n"
        "We should delve into the parser.\n"
    )
    res = lint_text(text, path="doc.md")
    assert len(res.findings) == 1
    finding = res.findings[0]
    assert finding.rule_id == "PL001"
    assert finding.line == 11
    assert finding.col == 11
    assert finding.excerpt == "delve into"


def test_links_keep_label_and_strip_url() -> None:
    text = "Read [the tapestry guide](https://example.com/delve-into/game-changer) today.\n"
    res = lint_text(text, path="links.md")
    excerpts = [f.excerpt.lower() for f in res.findings if f.rule_id == "PL001"]
    assert excerpts == ["tapestry"]
    assert res.findings[0].line == 1
    assert res.findings[0].col == 11


def test_markdown_table_ignored_by_default_and_linted_when_enabled() -> None:
    text = (
        "# Reference\n\n"
        "| Option | Note |\n"
        "| ------ | ---- |\n"
        "| flag   | A real game-changer for scripts |\n"
    )
    default_res = lint_text(text, path="ref.md")
    assert default_res.findings == []

    with_tables = lint_text(text, path="ref.md", config=LintConfig(ignore_tables=False))
    assert any(f.rule_id == "PL001" for f in with_tables.findings)


def test_abbreviations_and_decimals_do_not_split_sentences() -> None:
    text = "Dr. Ada tested v1.2 (e.g. latency under 3.14 ms) yesterday. Results matched.\n"
    doc = parse_document(text)
    assert len(doc.sentences) == 2
    assert doc.sentences[0].text.startswith("Dr. Ada")
    assert doc.sentences[1].text == "Results matched."


def test_syllable_counter_handles_common_patterns() -> None:
    assert count_syllables("cat") == 1
    assert count_syllables("code") == 1
    assert count_syllables("table") == 2
    assert count_syllables("deterministic") >= 4
    assert count_syllables("worked") == 1
    assert count_syllables("started") == 2


def test_inline_suppression_directives() -> None:
    text = (
        "<!-- prose-lint: disable-next-line PL001 -->\n"
        "We delve into the log parser here.\n"
        "<!-- prose-lint: disable PL001 -->\n"
        "This tapestry is a game-changer.\n"
        "<!-- prose-lint: enable PL001 -->\n"
        "Now we delve into the final pass.\n"
    )
    res = lint_text(text, path="suppressed.md")
    pl001 = [f for f in res.findings if f.rule_id == "PL001"]
    assert len(pl001) == 1
    assert pl001[0].line == 6
