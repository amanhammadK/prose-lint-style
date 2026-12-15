"""Tests for all seven editorial lint rules (PL001-PL007)."""

from __future__ import annotations

from prose_lint.config import LintConfig
from prose_lint.engine import lint_text
from prose_lint.models import Severity


def test_pl001_ai_cliches_deduplicated_and_configurable() -> None:
    text = (
        "In today's fast-paced world, we delve into a rich tapestry of tools. "
        "This library is a game-changer that helps teams leverage seamlessly.\n"
    )
    res = lint_text(text)
    cliches = [f for f in res.findings if f.rule_id == "PL001"]
    excerpts = [f.excerpt.lower() for f in cliches]
    assert "in today's fast-paced world" in excerpts
    assert "delve into" in excerpts
    assert "delve" not in excerpts  # No duplicate overlap with "delve into"
    assert "rich tapestry" in excerpts
    assert "game-changer" in excerpts
    assert "leverage seamlessly" in excerpts
    assert all(f.severity is Severity.ERROR for f in cliches)

    cfg = LintConfig(
        allow_phrases=("game-changer",),
        extra_cliches=("magic sauce",),
    )
    res2 = lint_text("Our magic sauce is a game-changer.\n", config=cfg)
    excerpts2 = [f.excerpt.lower() for f in res2.findings if f.rule_id == "PL001"]
    assert excerpts2 == ["magic sauce"]


def test_pl002_em_dash_overuse_and_cli_flag_safety() -> None:
    # CLI flags like --format and --fail-on must never trigger PL002.
    cli_text = "Run the check command with --format json and --fail-on warning in CI.\n"
    cli_res = lint_text(cli_text, config=LintConfig(max_em_dashes=0))
    assert [f for f in cli_res.findings if f.rule_id == "PL002"] == []

    # Chained Unicode em-dashes and ASCII em-dashes trigger PL002.
    heavy = (
        "The service — built in Python — parses queues — and retries jobs.\n"
        "Retries work -- usually -- without manual steps.\n"
    )
    res = lint_text(heavy)
    pl002 = [f for f in res.findings if f.rule_id == "PL002"]
    assert res.metrics.em_dash_count == 5
    assert len(pl002) >= 3

    # Strict cap max_em_dashes=0 catches a single em-dash.
    one_dash = "The parser runs locally — no network calls.\n"
    strict_res = lint_text(one_dash, config=LintConfig(max_em_dashes=0))
    assert len([f for f in strict_res.findings if f.rule_id == "PL002"]) == 1


def test_pl003_passive_voice_cluster_and_adjective_exclusion() -> None:
    passive_doc = (
        "The request is validated by the gateway. "
        "The payload was written to disk before replication. "
        "Errors are logged by the worker process. "
        "Alerts were sent to the on-call rotation.\n"
    )
    res = lint_text(passive_doc)
    pl003 = [f for f in res.findings if f.rule_id == "PL003"]
    assert res.metrics.passive_sentence_count == 4
    assert len(pl003) >= 2  # cluster finding + document passive ratio finding

    # Predicate adjectives like "tired" or "excited" should not be flagged as passive voice.
    adj_doc = (
        "The team was tired after the migration. "
        "Engineers were excited about the lower latency. "
        "Users felt satisfied with faster boot times.\n"
    )
    adj_res = lint_text(adj_doc)
    assert adj_res.metrics.passive_sentence_count == 0
    assert [f for f in adj_res.findings if f.rule_id == "PL003"] == []


def test_pl004_hedge_word_bloat_and_verbose_fillers() -> None:
    hedgy = (
        "At this point in time, the cache basically actually works very well. "
        "Due to the fact that traffic is somewhat unpredictable, it tends to "
        "just merely drop a few packets, perhaps maybe occasionally.\n"
    )
    res = lint_text(hedgy)
    pl004 = [f for f in res.findings if f.rule_id == "PL004"]
    messages = [f.message for f in pl004]
    assert any("At this point in time" in m for m in messages)
    assert any("Due to the fact that" in m for m in messages)
    assert any("stacks" in m for m in messages)
    assert res.metrics.hedge_count >= 8


def test_pl005_repetitive_sentence_openers() -> None:
    text = (
        "The server boots in two seconds. "
        "The server binds to port eight thousand. "
        "The server accepts incoming TCP connections. "
        "The server writes structured logs.\n"
    )
    res = lint_text(text)
    pl005 = [f for f in res.findings if f.rule_id == "PL005"]
    assert len(pl005) == 1
    assert "4 consecutive sentences start with 'The'" in pl005[0].message


def test_pl005_paragraph_opener_dominance() -> None:
    text = (
        "This tool reads Markdown files. "
        "It strips fenced blocks first. "
        "This tool splits paragraphs into sentences. "
        "Parsers track source coordinates carefully. "
        "This tool formats JSON reports.\n"
    )
    res = lint_text(text)
    pl005 = [f for f in res.findings if f.rule_id == "PL005"]
    assert len(pl005) == 1
    assert "Opener 'this' starts 3/5 sentences" in pl005[0].message


def test_pl006_sentence_monotony_detects_flat_rhythm_and_accepts_varied_prose() -> None:
    flat_text = (
        "Workers read incoming messages from the local durable queue. "
        "Routers forward matching payloads into the regional worker pool. "
        "Checkers validate required fields before storing any user record. "
        "Monitors record average latency across every active backend node. "
        "Writers flush buffered entries into the primary storage engine. "
        "Clients retry failed lookups using a bounded backoff timer.\n"
    )
    flat_res = lint_text(flat_text)
    assert flat_res.metrics.sentence_length_cv < 0.25
    assert any(f.rule_id == "PL006" for f in flat_res.findings)

    varied_text = (
        "Latency spiked. "
        "When the primary replica stalled during compaction, incoming requests queued behind "
        "the write lock until connection pools saturated across all three availability zones. "
        "We cut batch size in half. "
        "Throughput stabilized within forty seconds, and p99 latency dropped from 900 ms back "
        "to 18 ms without restarting the cluster. "
        "Simple fix.\n"
    )
    varied_res = lint_text(varied_text)
    assert varied_res.metrics.sentence_length_cv > 0.45
    assert [f for f in varied_res.findings if f.rule_id == "PL006"] == []


def test_pl007_reading_complexity_and_long_sentences() -> None:
    dense_text = (
        "Notwithstanding organizational architectural fragmentation across heterogeneous "
        "microservices ecosystems, deterministic observability instrumentation necessitates "
        "comprehensive standardization of telemetric correlation identifiers alongside "
        "cryptographically verifiable provenance metadata throughout distributed asynchronous "
        "communication topologies under concurrent operational load across every production "
        "deployment environment and regional failover cluster. "
        "Consequently, multidimensional interoperability frameworks mandate rigorous "
        "reconciliation of incompatible serialization specifications.\n"
    )
    res = lint_text(dense_text)
    pl007 = [f for f in res.findings if f.rule_id == "PL007"]
    assert res.metrics.flesch_kincaid_grade > 14.0
    assert any("Flesch-Kincaid grade level" in f.message for f in pl007)
    assert any("Sentence has" in f.message for f in pl007)


def test_clean_technical_prose_passes_with_zero_findings() -> None:
    clean = (
        "# Queue Worker\n\n"
        "The worker reads jobs from Redis. "
        "Each job carries a timeout, a retry limit, and a JSON payload that the handler "
        "validates before touching PostgreSQL. "
        "Failures return to the dead-letter queue.\n\n"
        "Run `prose-lint check docs/` in CI to catch style regressions before merge. "
        "Short checks keep docs crisp.\n"
    )
    res = lint_text(clean, path="README.md")
    assert res.findings == []
    assert res.metrics.word_count > 40
    assert res.metrics.sentence_count >= 5
