"""Built-in editorial lint rules and deterministic detectors."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from prose_lint.config import LintConfig
from prose_lint.models import DocumentMetrics, Finding, RuleSpec, SentenceInfo, Severity
from prose_lint.parser import ParsedDocument

RULES: tuple[RuleSpec, ...] = (
    RuleSpec(
        rule_id="PL001",
        slug="ai-cliche",
        default_severity=Severity.ERROR,
        summary="Overused AI-cliche phrase or empty marketing buzzword",
        description=(
            "Flags boilerplate phrases commonly produced by LLMs and promotional copy "
            "(for example 'delve into', 'in today's fast-paced world', 'tapestry', "
            "'game-changer', or 'leverage seamlessly')."
        ),
    ),
    RuleSpec(
        rule_id="PL002",
        slug="em-dash-overuse",
        default_severity=Severity.WARNING,
        summary="Excessive em-dash usage in prose",
        description=(
            "Flags sentences with multiple em-dashes and documents whose em-dash density "
            "exceeds the configured threshold."
        ),
    ),
    RuleSpec(
        rule_id="PL003",
        slug="passive-voice-cluster",
        default_severity=Severity.WARNING,
        summary="Consecutive passive-voice sentences or high passive ratio",
        description=(
            "Detects clusters of passive-voice constructions ('be' auxiliary plus past "
            "participle) and elevated document-wide passive-voice ratios."
        ),
    ),
    RuleSpec(
        rule_id="PL004",
        slug="hedge-word-bloat",
        default_severity=Severity.WARNING,
        summary="Filler hedges, weak qualifiers, or wordy padding",
        description=(
            "Detects stacked hedge words in a single sentence, verbose filler phrases, "
            "and high document-wide hedge density."
        ),
    ),
    RuleSpec(
        rule_id="PL005",
        slug="repetitive-opener",
        default_severity=Severity.WARNING,
        summary="Repeated sentence-opening words or phrases",
        description=(
            "Flags consecutive sentences starting with the same word or bigram, and "
            "paragraphs dominated by a single opening word."
        ),
    ),
    RuleSpec(
        rule_id="PL006",
        slug="sentence-monotony",
        default_severity=Severity.WARNING,
        summary="Flat sentence-length rhythm or low burstiness",
        description=(
            "Measures sentence-length coefficient of variation and burstiness, flagging "
            "monotonous prose or flat sliding windows of uniform sentence lengths."
        ),
    ),
    RuleSpec(
        rule_id="PL007",
        slug="reading-complexity",
        default_severity=Severity.INFO,
        summary="High Flesch-Kincaid grade level or overly long sentences",
        description=(
            "Computes Flesch-Kincaid Grade Level and flags documents outside target "
            "readability bounds or individual sentences exceeding max word count."
        ),
    ),
)

RULE_BY_ID: dict[str, RuleSpec] = {spec.rule_id: spec for spec in RULES}

# (phrase, replacement suggestion)
DEFAULT_AI_CLICHES: tuple[tuple[str, str], ...] = (
    ("in today's fast-paced world", "Cut the throat-clearing opener and state the point directly."),
    ("in today's digital age", "Cut the generic framing and name the concrete context."),
    ("in today's rapidly evolving", "Replace with the specific change or timeline."),
    ("in an era of", "Name the concrete condition instead of 'in an era of'."),
    ("in the ever-evolving landscape", "Cut this cliche and name the domain specifically."),
    ("ever-evolving landscape", "Describe the actual change instead of 'ever-evolving landscape'."),
    ("delve into", "Use 'examine', 'inspect', 'cover', or 'analyze'."),
    ("delving into", "Use 'examining', 'inspecting', or 'analyzing'."),
    ("delves into", "Use 'examines', 'inspects', or 'analyzes'."),
    ("delve", "Use 'examine', 'inspect', or 'explore'."),
    ("rich tapestry", "Replace with concrete items or structure."),
    ("tapestry", "Use a direct noun like 'mix', 'set', or 'structure'."),
    ("game-changer", "Explain the measurable impact instead of 'game-changer'."),
    ("game changer", "Explain the measurable impact instead of 'game changer'."),
    ("leverage seamlessly", "Use 'use' or 'integrate' and explain how."),
    ("seamlessly integrate", "Use 'integrate' and specify the interface."),
    ("seamlessly", "Cut 'seamlessly' or state what requires no manual step."),
    ("it is important to note", "Delete this filler and state the fact directly."),
    ("it's important to note", "Delete this filler and state the fact directly."),
    ("it is worth noting", "Delete this filler and state the fact directly."),
    ("it's worth noting", "Delete this filler and state the fact directly."),
    ("at the end of the day", "State the conclusion directly."),
    ("unlock the power of", "State what the tool actually enables."),
    ("unleash the power of", "State what the tool actually enables."),
    ("unlock new possibilities", "List the concrete capability gained."),
    ("supercharge", "State the specific speed or capability improvement."),
    ("revolutionize", "Describe the concrete change without hype."),
    ("revolutionary", "Describe what is measurably different."),
    ("cutting-edge", "Name the specific technique, version, or benchmark."),
    ("next-level", "Replace with a measurable improvement."),
    ("embark on a journey", "Describe the actual workflow or steps."),
    ("navigate the complexities", "Name the specific challenge and how to handle it."),
    ("testament to", "Replace with concrete evidence."),
    ("beacon of", "Use plain, literal wording."),
    ("pivotal role", "Use 'key role' or describe the exact responsibility."),
    ("foster a culture", "Describe the concrete practice or policy."),
    ("holistic approach", "Specify which components are covered together."),
    ("paradigm shift", "Name the architectural or behavioral change."),
    ("synergy", "Explain how the two parts interact."),
    ("deep dive into", "Use 'detailed look at' or 'analysis of'."),
    ("robust and scalable", "State concrete reliability or throughput guarantees."),
    ("empower users to", "Use 'let users' or 'allow users to'."),
    ("streamline your workflow", "State which step becomes faster or automated."),
    ("without further ado", "Cut this transition and start the next section."),
    ("underscore the importance", "Use 'highlight' or 'show why'."),
    ("meticulously crafted", "Describe the concrete engineering detail."),
    ("realm of", "Use 'area of', 'domain of', or omit entirely."),
    ("elevate your", "State the specific improvement."),
    ("transformative potential", "Describe the concrete expected effect."),
    ("push the boundaries of", "Name the specific limit being improved."),
)

# Verbose multi-word fillers flagged individually under PL004.
VERBOSE_FILLERS: tuple[tuple[str, str], ...] = (
    ("at this point in time", "Use 'now' or omit."),
    ("due to the fact that", "Use 'because'."),
    ("needless to say", "Cut this filler; if it is needless, omit it."),
    ("as a matter of fact", "Delete or state the fact directly."),
    ("for all intents and purposes", "Use 'effectively' or omit."),
    ("might possibly", "Remove the redundant modal ('might' or 'possibly')."),
    ("could potentially", "Remove the redundant modal ('could' or 'potentially')."),
    ("in order to", "Use 'to'."),
)

# Multi-word hedges counted toward sentence and document hedge bloat.
MULTIWORD_HEDGES: tuple[str, ...] = (
    "kind of",
    "sort of",
    "a bit of",
    "to some extent",
    "in a sense",
    "it seems that",
    "it appears that",
    "more or less",
    "for the most part",
    "by and large",
    "tends to",
    "in general",
    "more often than not",
)

# Single-word hedges and weak qualifiers.
SINGLE_WORD_HEDGES: frozenset[str] = frozenset(
    {
        "actually",
        "apparently",
        "arguably",
        "basically",
        "essentially",
        "fairly",
        "generally",
        "just",
        "literally",
        "maybe",
        "merely",
        "mostly",
        "perhaps",
        "possibly",
        "presumably",
        "probably",
        "quite",
        "rather",
        "really",
        "relatively",
        "seemingly",
        "simply",
        "slightly",
        "somewhat",
        "supposedly",
        "usually",
        "very",
        "virtually",
    }
)

# Auxiliary "be" forms that introduce English passive voice.
BE_AUXILIARIES: frozenset[str] = frozenset(
    {"am", "is", "are", "was", "were", "be", "been", "being"}
)

# Adverbs that commonly appear between "be" and a past participle.
PASSIVE_ADVERBS: frozenset[str] = frozenset(
    {
        "not",
        "never",
        "always",
        "often",
        "also",
        "already",
        "still",
        "now",
        "then",
        "here",
        "there",
        "only",
        "just",
        "soon",
        "well",
        "best",
        "better",
        "less",
        "more",
        "most",
        "ever",
    }
)

# Irregular English past participles used in passive constructions.
IRREGULAR_PARTICIPLES: frozenset[str] = frozenset(
    {
        "awoken",
        "beaten",
        "begun",
        "bent",
        "bet",
        "bitten",
        "blown",
        "born",
        "borne",
        "bought",
        "bound",
        "broadcast",
        "broken",
        "brought",
        "built",
        "burnt",
        "burst",
        "cast",
        "caught",
        "chosen",
        "clung",
        "cut",
        "dealt",
        "done",
        "drawn",
        "driven",
        "drunk",
        "dug",
        "eaten",
        "fed",
        "felt",
        "flung",
        "forbidden",
        "forecast",
        "foreseen",
        "forgiven",
        "forgotten",
        "fought",
        "found",
        "frozen",
        "given",
        "ground",
        "grown",
        "heard",
        "held",
        "hidden",
        "hit",
        "hung",
        "hurt",
        "input",
        "kept",
        "known",
        "laid",
        "led",
        "left",
        "lent",
        "let",
        "lit",
        "lost",
        "made",
        "meant",
        "met",
        "misled",
        "offset",
        "output",
        "overcome",
        "overseen",
        "overtaken",
        "overwritten",
        "paid",
        "proven",
        "put",
        "read",
        "rebuilt",
        "relaid",
        "repaid",
        "reset",
        "rewritten",
        "ridden",
        "rung",
        "run",
        "said",
        "seen",
        "sent",
        "set",
        "shaken",
        "shed",
        "shot",
        "shown",
        "shrunk",
        "shut",
        "slain",
        "sold",
        "sought",
        "spent",
        "split",
        "spoken",
        "spread",
        "spun",
        "stolen",
        "struck",
        "strung",
        "stuck",
        "stung",
        "sung",
        "sunk",
        "swept",
        "sworn",
        "swung",
        "taken",
        "taught",
        "thought",
        "thrown",
        "told",
        "torn",
        "undergone",
        "understood",
        "undertaken",
        "upheld",
        "upset",
        "withdrawn",
        "withheld",
        "woken",
        "won",
        "worn",
        "wound",
        "woven",
        "written",
        "wrung",
    }
)

# Common "-ed" words that function primarily as predicate adjectives rather than passive verbs.
NON_PASSIVE_ED_WORDS: frozenset[str] = frozenset(
    {
        "aged",
        "amazed",
        "amused",
        "annoyed",
        "ashamed",
        "astonished",
        "balanced",
        "beloved",
        "blessed",
        "bored",
        "complicated",
        "concerned",
        "confused",
        "crowded",
        "cursed",
        "dedicated",
        "delighted",
        "depressed",
        "determined",
        "devoted",
        "disappointed",
        "distinguished",
        "educated",
        "embarrassed",
        "excited",
        "exhausted",
        "experienced",
        "fascinated",
        "frightened",
        "frustrated",
        "hundred",
        "interested",
        "isolated",
        "learned",
        "limited",
        "married",
        "naked",
        "organized",
        "pleased",
        "prepared",
        "qualified",
        "relaxed",
        "relieved",
        "sacred",
        "satisfied",
        "scared",
        "shocked",
        "sophisticated",
        "stressed",
        "surprised",
        "talented",
        "terrified",
        "thrilled",
        "tired",
        "united",
        "wicked",
        "worried",
        "wretched",
    }
)

EM_DASH_UNICODE_RE = re.compile(r"\u2014")
EM_DASH_ALL_RE = re.compile(r"\u2014|(?<=[A-Za-z0-9])--(?=[A-Za-z0-9])|(?<=[ \t])--(?=[ \t])")


@dataclass(frozen=True)
class PassiveHit:
    """A passive construction located within a sentence."""

    sentence: SentenceInfo
    phrase: str
    line: int
    col: int


@dataclass(frozen=True)
class HedgeHit:
    """A hedge word or verbose filler phrase match."""

    phrase: str
    start: int
    end: int
    line: int
    col: int
    verbose_suggestion: str = ""


def _build_phrase_pattern(phrase: str) -> re.Pattern[str]:
    escaped = re.escape(phrase.strip())
    escaped = escaped.replace(r"\ ", r"\s+")
    escaped = escaped.replace("'", r"['’]")
    return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE)


def _clip_excerpt(text: str, max_len: int = 90) -> str:
    compact = " ".join(text.split())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 3].rstrip() + "..."


def _is_past_participle(word_lower: str) -> bool:
    if word_lower in IRREGULAR_PARTICIPLES:
        return True
    if word_lower in NON_PASSIVE_ED_WORDS:
        return False
    if word_lower.endswith("ed") and len(word_lower) >= 4:
        return True
    return False


def _is_passive_adverb(word_lower: str) -> bool:
    if word_lower in PASSIVE_ADVERBS:
        return True
    return word_lower.endswith("ly") and len(word_lower) >= 4


def find_passive_constructions(doc: ParsedDocument) -> list[PassiveHit]:
    """Detect passive-voice constructions across parsed sentences."""
    hits: list[PassiveHit] = []
    masked = doc.masked_text
    for sentence in doc.sentences:
        words = sentence.words
        n = len(words)
        i = 0
        while i < n:
            w = words[i].lower
            # Support contractions ending in 's or 're (e.g. "it's written", "they're built")
            is_be = (
                w in BE_AUXILIARIES
                or w.endswith("'s")
                or w.endswith("’s")
                or w.endswith("'re")
                or w.endswith("’re")
            )
            if not is_be:
                i += 1
                continue

            # Look ahead past up to 2 adverbs (plus optional "being") for a past participle.
            j = i + 1
            adverb_steps = 0
            while j < n and adverb_steps < 2 and _is_passive_adverb(words[j].lower):
                j += 1
                adverb_steps += 1
            if j < n and words[j].lower == "being":
                j += 1
                if j < n and _is_passive_adverb(words[j].lower):
                    j += 1

            if j < n and _is_past_participle(words[j].lower):
                between = masked[words[i].end : words[j].start]
                if not any(ch in ",;:()[]" for ch in between):
                    phrase = " ".join(tok.text for tok in words[i : j + 1])
                    hits.append(
                        PassiveHit(
                            sentence=sentence,
                            phrase=phrase,
                            line=words[i].line,
                            col=words[i].col,
                        )
                    )
                    i = j + 1
                    continue
            i += 1
    return hits


def find_em_dashes(doc: ParsedDocument, config: LintConfig) -> list[tuple[int, int, int, int, str]]:
    """Return list of (start, end, line, col, matched_text) for em-dashes in masked prose."""
    pattern = EM_DASH_ALL_RE if config.treat_double_hyphen_as_em_dash else EM_DASH_UNICODE_RE
    results: list[tuple[int, int, int, int, str]] = []
    for match in pattern.finditer(doc.masked_text):
        line, col = doc.offset_to_line_col(match.start())
        results.append((match.start(), match.end(), line, col, match.group(0)))
    return results


def find_hedges(doc: ParsedDocument, config: LintConfig) -> list[HedgeHit]:
    """Find non-overlapping hedge words and verbose filler phrases."""
    raw_hits: list[HedgeHit] = []
    text = doc.masked_text

    # 1. Verbose fillers
    for phrase, suggestion in VERBOSE_FILLERS:
        pat = _build_phrase_pattern(phrase)
        for m in pat.finditer(text):
            line, col = doc.offset_to_line_col(m.start())
            raw_hits.append(
                HedgeHit(
                    phrase=m.group(0),
                    start=m.start(),
                    end=m.end(),
                    line=line,
                    col=col,
                    verbose_suggestion=suggestion,
                )
            )

    # 2. Multi-word hedges + user extra hedges
    for phrase in (*MULTIWORD_HEDGES, *config.extra_hedges):
        pat = _build_phrase_pattern(phrase)
        for m in pat.finditer(text):
            line, col = doc.offset_to_line_col(m.start())
            raw_hits.append(
                HedgeHit(
                    phrase=m.group(0),
                    start=m.start(),
                    end=m.end(),
                    line=line,
                    col=col,
                )
            )

    # 3. Single-word hedges from tokenized words
    for sentence in doc.sentences:
        for tok in sentence.words:
            if tok.lower in SINGLE_WORD_HEDGES:
                raw_hits.append(
                    HedgeHit(
                        phrase=tok.text,
                        start=tok.start,
                        end=tok.end,
                        line=tok.line,
                        col=tok.col,
                    )
                )

    # Deduplicate overlapping spans, preferring longer / verbose phrases.
    raw_hits.sort(key=lambda h: (h.start, -(h.end - h.start), 0 if h.verbose_suggestion else 1))
    deduped: list[HedgeHit] = []
    last_end = -1
    for hit in raw_hits:
        if hit.start < last_end:
            continue
        deduped.append(hit)
        last_end = hit.end
    return deduped


def compute_metrics(
    doc: ParsedDocument,
    em_dashes: list[tuple[int, int, int, int, str]],
    passive_hits: list[PassiveHit],
    hedge_hits: list[HedgeHit],
) -> DocumentMetrics:
    """Compute quantitative readability, rhythm, and style metrics."""
    sentences = doc.sentences
    sentence_count = len(sentences)
    word_count = sum(s.word_count for s in sentences)
    syllable_count = sum(s.syllable_count for s in sentences)
    em_dash_count = len(em_dashes)
    em_dashes_per_1k = (em_dash_count * 1000.0 / word_count) if word_count > 0 else 0.0

    passive_sentence_starts = {hit.sentence.start for hit in passive_hits}
    passive_sentence_count = len(passive_sentence_starts)
    passive_ratio = (passive_sentence_count / sentence_count) if sentence_count > 0 else 0.0

    hedge_count = len(hedge_hits)
    hedge_ratio = (hedge_count / word_count) if word_count > 0 else 0.0

    if sentence_count > 0 and word_count > 0:
        lengths = [s.word_count for s in sentences]
        avg_len = word_count / sentence_count
        variance = sum((x - avg_len) ** 2 for x in lengths) / sentence_count
        stdev = math.sqrt(variance)
        cv = (stdev / avg_len) if avg_len > 0 else 0.0
        burstiness = ((stdev - avg_len) / (stdev + avg_len)) if (stdev + avg_len) > 0 else 0.0
        fk_grade = (
            0.39 * (word_count / sentence_count) + 11.8 * (syllable_count / word_count) - 15.59
        )
        fre = 206.835 - 1.015 * (word_count / sentence_count) - 84.6 * (syllable_count / word_count)
    else:
        avg_len = 0.0
        stdev = 0.0
        cv = 0.0
        burstiness = 0.0
        fk_grade = 0.0
        fre = 0.0

    return DocumentMetrics(
        word_count=word_count,
        sentence_count=sentence_count,
        paragraph_count=doc.paragraph_count,
        syllable_count=syllable_count,
        em_dash_count=em_dash_count,
        em_dashes_per_1k_words=em_dashes_per_1k,
        passive_sentence_count=passive_sentence_count,
        passive_sentence_ratio=passive_ratio,
        hedge_count=hedge_count,
        hedge_ratio=hedge_ratio,
        avg_sentence_words=avg_len,
        sentence_length_stdev=stdev,
        sentence_length_cv=cv,
        burstiness=burstiness,
        flesch_kincaid_grade=max(0.0, fk_grade),
        flesch_reading_ease=fre,
    )


def check_ai_cliches(doc: ParsedDocument, path: str, config: LintConfig) -> list[Finding]:
    """PL001: Detect overused AI-cliche phrases and buzzwords."""
    spec = RULE_BY_ID["PL001"]
    severity = config.severity_for(spec.rule_id, spec.default_severity)
    if severity is None:
        return []

    allow_set = {p.lower() for p in config.allow_phrases}
    entries: list[tuple[str, str]] = list(DEFAULT_AI_CLICHES)
    for custom in config.extra_cliches:
        entries.append((custom, "Replace this configured cliche phrase with direct wording."))

    candidates: list[tuple[int, int, str, str]] = []
    for phrase, suggestion in entries:
        if phrase.lower() in allow_set:
            continue
        pattern = _build_phrase_pattern(phrase)
        for match in pattern.finditer(doc.masked_text):
            matched_text = match.group(0)
            if matched_text.lower() in allow_set:
                continue
            candidates.append((match.start(), match.end(), matched_text, suggestion))

    # Deduplicate overlapping spans (prefer longer match like "delve into" over "delve").
    candidates.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    findings: list[Finding] = []
    last_end = -1
    for start, end, matched_text, suggestion in candidates:
        if start < last_end:
            continue
        last_end = end
        line, col = doc.offset_to_line_col(start)
        findings.append(
            Finding(
                rule_id=spec.rule_id,
                slug=spec.slug,
                severity=severity,
                message=f"Overused AI-cliche phrase '{matched_text}'.",
                path=path,
                line=line,
                col=col,
                end_col=col + (end - start),
                excerpt=matched_text,
                suggestion=suggestion,
            )
        )
    return findings


def check_em_dashes(
    doc: ParsedDocument,
    path: str,
    config: LintConfig,
    em_dashes: list[tuple[int, int, int, int, str]],
    metrics: DocumentMetrics,
) -> list[Finding]:
    """PL002: Detect em-dash overuse per sentence and across the document."""
    spec = RULE_BY_ID["PL002"]
    severity = config.severity_for(spec.rule_id, spec.default_severity)
    if severity is None or not em_dashes:
        return []

    findings: list[Finding] = []
    flagged_offsets: set[int] = set()

    # 1. Per-sentence cap (e.g. multiple em-dashes inside one sentence).
    for sentence in doc.sentences:
        sent_dashes = [d for d in em_dashes if sentence.start <= d[0] < sentence.end]
        if len(sent_dashes) > config.max_em_dashes_per_sentence:
            for start, _end, line, col, matched in sent_dashes[config.max_em_dashes_per_sentence :]:
                flagged_offsets.add(start)
                findings.append(
                    Finding(
                        rule_id=spec.rule_id,
                        slug=spec.slug,
                        severity=severity,
                        message=(
                            f"Sentence contains {len(sent_dashes)} em-dashes "
                            f"(max {config.max_em_dashes_per_sentence} per sentence)."
                        ),
                        path=path,
                        line=line,
                        col=col,
                        end_col=col + len(matched),
                        excerpt=_clip_excerpt(sentence.text),
                        suggestion=(
                            "Replace paired or chained em-dashes with commas, "
                            "parentheses, or separate sentences."
                        ),
                    )
                )

    # 2. Document-level cap or density cap.
    if config.max_em_dashes is not None:
        allowed_total = config.max_em_dashes
        exceeded = len(em_dashes) > allowed_total
        reason = f"Em-dash count ({len(em_dashes)}) exceeds max_em_dashes={allowed_total}."
    else:
        if config.max_em_dashes_per_1k_words <= 0.0:
            allowed_total = 0
        else:
            allowed_total = max(
                1, int(metrics.word_count * config.max_em_dashes_per_1k_words / 1000.0)
            )
        exceeded = (
            len(em_dashes) > allowed_total
            and metrics.em_dashes_per_1k_words > config.max_em_dashes_per_1k_words
        )
        reason = (
            f"Em-dash density is {metrics.em_dashes_per_1k_words:.1f}/1k words "
            f"({len(em_dashes)} total, max {config.max_em_dashes_per_1k_words:.1f}/1k)."
        )

    if exceeded:
        for start, _end, line, col, matched in em_dashes[allowed_total:]:
            if start in flagged_offsets:
                continue
            flagged_offsets.add(start)
            findings.append(
                Finding(
                    rule_id=spec.rule_id,
                    slug=spec.slug,
                    severity=severity,
                    message=reason,
                    path=path,
                    line=line,
                    col=col,
                    end_col=col + len(matched),
                    excerpt=matched,
                    suggestion="Use commas, colons, parentheses, or split into two sentences.",
                )
            )

    return findings


def check_passive_voice(
    doc: ParsedDocument,
    path: str,
    config: LintConfig,
    passive_hits: list[PassiveHit],
    metrics: DocumentMetrics,
) -> list[Finding]:
    """PL003: Detect passive-voice clusters and high document-wide passive ratio."""
    spec = RULE_BY_ID["PL003"]
    severity = config.severity_for(spec.rule_id, spec.default_severity)
    if severity is None or not passive_hits:
        return []

    hits_by_sentence: dict[int, list[PassiveHit]] = {}
    for hit in passive_hits:
        hits_by_sentence.setdefault(hit.sentence.start, []).append(hit)

    findings: list[Finding] = []
    sentences = doc.sentences

    # 1. Consecutive passive sentences within the same paragraph.
    run: list[SentenceInfo] = []

    def _flush_run() -> None:
        if len(run) >= config.passive_cluster_min:
            first_sent = run[0]
            first_hit = hits_by_sentence[first_sent.start][0]
            phrases = ", ".join(f"'{hits_by_sentence[s.start][0].phrase}'" for s in run[:4])
            findings.append(
                Finding(
                    rule_id=spec.rule_id,
                    slug=spec.slug,
                    severity=severity,
                    message=(
                        f"Passive-voice cluster of {len(run)} consecutive sentences ({phrases})."
                    ),
                    path=path,
                    line=first_hit.line,
                    col=first_hit.col,
                    end_col=first_hit.col + len(first_hit.phrase),
                    excerpt=_clip_excerpt(first_sent.text),
                    suggestion="Rewrite with explicit actors and active verbs.",
                )
            )
        run.clear()

    prev_para: int | None = None
    for sentence in sentences:
        is_passive = sentence.start in hits_by_sentence
        if is_passive and (prev_para is None or sentence.paragraph_index == prev_para):
            run.append(sentence)
        else:
            _flush_run()
            if is_passive:
                run.append(sentence)
        prev_para = sentence.paragraph_index
    _flush_run()

    # 2. Document-wide passive sentence ratio threshold.
    if (
        metrics.sentence_count >= config.min_sentences_for_passive_ratio
        and metrics.passive_sentence_ratio > config.max_passive_ratio
    ):
        first_hit = passive_hits[0]
        findings.append(
            Finding(
                rule_id=spec.rule_id,
                slug=spec.slug,
                severity=severity,
                message=(
                    f"Passive voice appears in {metrics.passive_sentence_count}/"
                    f"{metrics.sentence_count} sentences "
                    f"({metrics.passive_sentence_ratio * 100:.0f}%, "
                    f"max {config.max_passive_ratio * 100:.0f}%)."
                ),
                path=path,
                line=first_hit.line,
                col=first_hit.col,
                excerpt=first_hit.phrase,
                suggestion="Prefer active voice so subjects perform actions directly.",
            )
        )

    return findings


def check_hedges(
    doc: ParsedDocument,
    path: str,
    config: LintConfig,
    hedge_hits: list[HedgeHit],
    metrics: DocumentMetrics,
) -> list[Finding]:
    """PL004: Detect verbose filler phrases, stacked sentence hedges, and high hedge density."""
    spec = RULE_BY_ID["PL004"]
    severity = config.severity_for(spec.rule_id, spec.default_severity)
    if severity is None or not hedge_hits:
        return []

    findings: list[Finding] = []

    # 1. Always flag verbose multi-word filler phrases directly.
    for hit in hedge_hits:
        if hit.verbose_suggestion:
            findings.append(
                Finding(
                    rule_id=spec.rule_id,
                    slug=spec.slug,
                    severity=severity,
                    message=f"Verbose filler phrase '{hit.phrase}'.",
                    path=path,
                    line=hit.line,
                    col=hit.col,
                    end_col=hit.col + (hit.end - hit.start),
                    excerpt=hit.phrase,
                    suggestion=hit.verbose_suggestion,
                )
            )

    # 2. Stacked hedges within a single sentence.
    for sentence in doc.sentences:
        sent_hits = [h for h in hedge_hits if sentence.start <= h.start < sentence.end]
        if len(sent_hits) >= config.max_hedges_per_sentence:
            first = sent_hits[0]
            listed = ", ".join(f"'{h.phrase}'" for h in sent_hits[:4])
            findings.append(
                Finding(
                    rule_id=spec.rule_id,
                    slug=spec.slug,
                    severity=severity,
                    message=(f"Sentence stacks {len(sent_hits)} filler hedges ({listed})."),
                    path=path,
                    line=first.line,
                    col=first.col,
                    end_col=first.col + (first.end - first.start),
                    excerpt=_clip_excerpt(sentence.text),
                    suggestion="Cut weak qualifiers and commit to a direct statement.",
                )
            )

    # 3. Document-wide hedge density.
    if (
        metrics.word_count >= config.min_words_for_hedge_ratio
        and metrics.hedge_ratio > config.max_hedge_ratio
    ):
        first = hedge_hits[0]
        findings.append(
            Finding(
                rule_id=spec.rule_id,
                slug=spec.slug,
                severity=severity,
                message=(
                    f"Hedge-word density is {metrics.hedge_ratio * 100:.1f}% "
                    f"({metrics.hedge_count} hedges in {metrics.word_count} words, "
                    f"max {config.max_hedge_ratio * 100:.1f}%)."
                ),
                path=path,
                line=first.line,
                col=first.col,
                excerpt=first.phrase,
                suggestion=(
                    "Tighten prose by removing qualifiers such as "
                    "'basically', 'actually', 'very', or 'just'."
                ),
            )
        )

    return findings


def check_repetitive_openers(doc: ParsedDocument, path: str, config: LintConfig) -> list[Finding]:
    """PL005: Detect consecutive sentences with identical openers and paragraph opener dominance."""
    spec = RULE_BY_ID["PL005"]
    severity = config.severity_for(spec.rule_id, spec.default_severity)
    if severity is None or not doc.sentences:
        return []

    findings: list[Finding] = []
    by_para: dict[int, list[SentenceInfo]] = {}
    for sent in doc.sentences:
        by_para.setdefault(sent.paragraph_index, []).append(sent)

    for para_sents in by_para.values():
        if len(para_sents) < 2:
            continue

        # 1. Consecutive identical first-word runs.
        run: list[SentenceInfo] = [para_sents[0]]
        for sent in para_sents[1:]:
            if sent.words[0].lower == run[-1].words[0].lower:
                run.append(sent)
            else:
                if len(run) > config.max_consecutive_openers:
                    first = run[0]
                    opener = first.words[0].text
                    findings.append(
                        Finding(
                            rule_id=spec.rule_id,
                            slug=spec.slug,
                            severity=severity,
                            message=(
                                f"{len(run)} consecutive sentences start with '{opener}' "
                                f"(max {config.max_consecutive_openers})."
                            ),
                            path=path,
                            line=first.line,
                            col=first.col,
                            end_col=first.col + len(opener),
                            excerpt=_clip_excerpt(first.text),
                            suggestion="Vary sentence openings or combine related clauses.",
                        )
                    )
                run = [sent]
        if len(run) > config.max_consecutive_openers:
            first = run[0]
            opener = first.words[0].text
            findings.append(
                Finding(
                    rule_id=spec.rule_id,
                    slug=spec.slug,
                    severity=severity,
                    message=(
                        f"{len(run)} consecutive sentences start with '{opener}' "
                        f"(max {config.max_consecutive_openers})."
                    ),
                    path=path,
                    line=first.line,
                    col=first.col,
                    end_col=first.col + len(opener),
                    excerpt=_clip_excerpt(first.text),
                    suggestion="Vary sentence openings or combine related clauses.",
                )
            )

        # 2. Paragraph opener dominance (for longer paragraphs).
        if len(para_sents) >= config.min_paragraph_sentences_for_opener_share:
            counts: dict[str, list[SentenceInfo]] = {}
            for sent in para_sents:
                key = sent.words[0].lower
                counts.setdefault(key, []).append(sent)
            top_word, matching_sents = max(counts.items(), key=lambda kv: len(kv[1]))
            share = len(matching_sents) / len(para_sents)
            if share > config.max_opener_share and len(matching_sents) >= 3:
                # Skip duplicate if already reported as a consecutive run on the same line.
                already_same = any(
                    f.line == matching_sents[0].line and f.rule_id == spec.rule_id for f in findings
                )
                if not already_same:
                    first = matching_sents[0]
                    count_match = len(matching_sents)
                    count_total = len(para_sents)
                    findings.append(
                        Finding(
                            rule_id=spec.rule_id,
                            slug=spec.slug,
                            severity=severity,
                            message=(
                                f"Opener '{top_word}' starts {count_match}/{count_total} "
                                f"sentences in this paragraph ({share * 100:.0f}%, "
                                f"max {config.max_opener_share * 100:.0f}%)."
                            ),
                            path=path,
                            line=first.line,
                            col=first.col,
                            excerpt=_clip_excerpt(first.text),
                            suggestion="Restructure sentences to vary subjects and openings.",
                        )
                    )

    return findings


def check_sentence_monotony(
    doc: ParsedDocument,
    path: str,
    config: LintConfig,
    metrics: DocumentMetrics,
) -> list[Finding]:
    """PL006: Detect flat sentence-length variance and monotonous sliding windows."""
    spec = RULE_BY_ID["PL006"]
    severity = config.severity_for(spec.rule_id, spec.default_severity)
    if severity is None:
        return []

    findings: list[Finding] = []
    sentences = doc.sentences

    # 1. Document-level coefficient of variation check.
    if (
        metrics.sentence_count >= config.min_sentences_for_variance
        and metrics.sentence_length_cv < config.min_sentence_cv
    ):
        first = sentences[0]
        findings.append(
            Finding(
                rule_id=spec.rule_id,
                slug=spec.slug,
                severity=severity,
                message=(
                    f"Flat sentence-length rhythm: CV={metrics.sentence_length_cv:.2f} "
                    f"(min {config.min_sentence_cv:.2f}), mean={metrics.avg_sentence_words:.1f}w, "
                    f"sd={metrics.sentence_length_stdev:.1f}w, "
                    f"burstiness={metrics.burstiness:.2f}."
                ),
                path=path,
                line=first.line,
                col=first.col,
                excerpt=_clip_excerpt(first.text),
                suggestion="Mix short punchy sentences with longer explanatory sentences.",
            )
        )

    # 2. Sliding-window uniform-length run check (pinpoints local flat stretches).
    win = config.monotony_window_size
    if len(sentences) >= win:
        i = 0
        while i <= len(sentences) - win:
            window = sentences[i : i + win]
            lengths = [s.word_count for s in window]
            mean_len = sum(lengths) / win
            band = max(lengths) - min(lengths)
            if mean_len >= 7.0 and band <= config.monotony_max_band:
                first = window[0]
                already_at_same_start = any(
                    f.rule_id == spec.rule_id and f.line == first.line for f in findings
                )
                if not already_at_same_start:
                    findings.append(
                        Finding(
                            rule_id=spec.rule_id,
                            slug=spec.slug,
                            severity=severity,
                            message=(
                                f"{win} consecutive sentences have nearly identical lengths "
                                f"({min(lengths)}-{max(lengths)} words, spread {band})."
                            ),
                            path=path,
                            line=first.line,
                            col=first.col,
                            excerpt=_clip_excerpt(first.text),
                            suggestion=(
                                "Break monotony by shortening or merging at least "
                                "one sentence in this stretch."
                            ),
                        )
                    )
                i += win
                continue
            i += 1

    return findings


def check_reading_complexity(
    doc: ParsedDocument,
    path: str,
    config: LintConfig,
    metrics: DocumentMetrics,
) -> list[Finding]:
    """PL007: Detect high reading-grade complexity and overly long sentences."""
    spec = RULE_BY_ID["PL007"]
    severity = config.severity_for(spec.rule_id, spec.default_severity)
    if severity is None:
        return []

    findings: list[Finding] = []

    if metrics.word_count >= config.min_words_for_grade:
        first_line = doc.sentences[0].line if doc.sentences else 1
        first_col = doc.sentences[0].col if doc.sentences else 1
        if metrics.flesch_kincaid_grade > config.max_grade_level:
            findings.append(
                Finding(
                    rule_id=spec.rule_id,
                    slug=spec.slug,
                    severity=severity,
                    message=(
                        f"Flesch-Kincaid grade level is {metrics.flesch_kincaid_grade:.1f} "
                        f"(max {config.max_grade_level:.1f}; reading ease "
                        f"{metrics.flesch_reading_ease:.1f})."
                    ),
                    path=path,
                    line=first_line,
                    col=first_col,
                    suggestion=(
                        "Shorten dense sentences and prefer plain words where precision allows."
                    ),
                )
            )
        elif (
            config.min_grade_level is not None
            and metrics.flesch_kincaid_grade < config.min_grade_level
        ):
            findings.append(
                Finding(
                    rule_id=spec.rule_id,
                    slug=spec.slug,
                    severity=severity,
                    message=(
                        f"Flesch-Kincaid grade level is {metrics.flesch_kincaid_grade:.1f} "
                        f"(min {config.min_grade_level:.1f})."
                    ),
                    path=path,
                    line=first_line,
                    col=first_col,
                    suggestion="Expand terse fragments with technical context where appropriate.",
                )
            )

    for sentence in doc.sentences:
        if sentence.word_count > config.max_sentence_words:
            findings.append(
                Finding(
                    rule_id=spec.rule_id,
                    slug=spec.slug,
                    severity=severity,
                    message=(
                        f"Sentence has {sentence.word_count} words "
                        f"(max {config.max_sentence_words})."
                    ),
                    path=path,
                    line=sentence.line,
                    col=sentence.col,
                    excerpt=_clip_excerpt(sentence.text),
                    suggestion="Split into two focused sentences.",
                )
            )

    return findings
