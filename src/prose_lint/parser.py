"""Markdown and plain-text parser with exact source-offset preservation."""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field

from prose_lint.config import normalize_rule_id
from prose_lint.models import SentenceInfo, WordToken

# Common abbreviations that end in a period without terminating a sentence.
ABBREVIATIONS: frozenset[str] = frozenset(
    {
        "e.g",
        "i.e",
        "etc",
        "vs",
        "v",
        "dr",
        "mr",
        "mrs",
        "ms",
        "prof",
        "sr",
        "jr",
        "st",
        "fig",
        "eq",
        "no",
        "vol",
        "inc",
        "ltd",
        "corp",
        "dept",
        "est",
        "approx",
        "jan",
        "feb",
        "mar",
        "apr",
        "jun",
        "jul",
        "aug",
        "sep",
        "sept",
        "oct",
        "nov",
        "dec",
    }
)

WORD_RE = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")
VOWEL_GROUP_RE = re.compile(r"[aeiouy]+")
DIRECTIVE_RE = re.compile(
    r"<!--\s*prose-lint:\s*(disable-next-line|disable|enable)(?:\s+([A-Za-z0-9_,\-\s]+?))?\s*-->",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SuppressionState:
    """Line-level rule suppression map extracted from inline HTML comments."""

    disabled_lines: dict[int, frozenset[str]] = field(default_factory=dict)

    def is_suppressed(self, line: int, rule_id: str) -> bool:
        suppressed = self.disabled_lines.get(line)
        if not suppressed:
            return False
        return "*" in suppressed or rule_id in suppressed


@dataclass(frozen=True)
class ParsedDocument:
    """Parsed prose view of a Markdown or plain-text document."""

    raw_text: str
    masked_text: str
    line_starts: tuple[int, ...]
    sentences: tuple[SentenceInfo, ...]
    paragraph_count: int
    suppressions: SuppressionState

    def offset_to_line_col(self, offset: int) -> tuple[int, int]:
        """Convert a 0-based character offset to 1-based (line, col)."""
        if not self.line_starts:
            return (1, 1)
        idx = bisect.bisect_right(self.line_starts, offset) - 1
        idx = max(0, idx)
        line = idx + 1
        col = offset - self.line_starts[idx] + 1
        return (line, col)


def count_syllables(word: str) -> int:
    """Estimate English syllable count for a single alphabetic word."""
    cleaned = re.sub(r"[^a-z]", "", word.lower())
    if not cleaned:
        return 0
    if len(cleaned) <= 3:
        return 1

    # Remove common silent suffixes before counting vowel nuclei.
    if cleaned.endswith("es") and len(cleaned) > 4 and cleaned[-3] not in "szxhc":
        cleaned = cleaned[:-2]
    elif cleaned.endswith("ed") and len(cleaned) > 4 and cleaned[-3] not in "td":
        cleaned = cleaned[:-2]
    elif cleaned.endswith("e") and not cleaned.endswith("le"):
        cleaned = cleaned[:-1]

    groups = VOWEL_GROUP_RE.findall(cleaned)
    count = len(groups)

    # Adjust for vowel hiatus patterns like "ia", "io", "eo", "ua" that split syllables.
    for hiatus in ("ia", "io", "eo", "ua", "uo"):
        if hiatus in cleaned and not cleaned.endswith("tion") and not cleaned.endswith("sion"):
            count += 1

    # Syllabic "-le" following a consonant (e.g. "table", "simple").
    if word.lower().endswith("le") and len(word) > 2 and word[-3].lower() not in "aeiouy":
        if not groups:
            count += 1

    return max(1, count)


def _compute_line_starts(text: str) -> tuple[int, ...]:
    starts = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            starts.append(idx + 1)
    return tuple(starts)


def _mask_span(chars: list[str], start: int, end: int) -> None:
    """Replace non-newline characters in [start, end) with spaces."""
    for i in range(max(0, start), min(len(chars), end)):
        if chars[i] != "\n":
            chars[i] = " "


def _extract_suppressions(text: str, line_starts: tuple[int, ...]) -> SuppressionState:
    """Parse <!-- prose-lint: disable/enable/disable-next-line ... --> comments."""
    total_lines = len(line_starts)
    active: set[str] = set()
    next_line_only: dict[int, set[str]] = {}
    events: dict[int, list[tuple[str, set[str]]]] = {}

    for match in DIRECTIVE_RE.finditer(text):
        action = match.group(1).lower()
        raw_rules = match.group(2)
        rule_set: set[str] = set()
        if raw_rules:
            for token in re.split(r"[\s,]+", raw_rules.strip()):
                if not token:
                    continue
                if token.lower() == "all":
                    rule_set.add("*")
                    continue
                try:
                    rule_set.add(normalize_rule_id(token))
                except ValueError:
                    continue
        if not rule_set:
            rule_set.add("*")

        line_idx = bisect.bisect_right(line_starts, match.start())
        events.setdefault(line_idx, []).append((action, rule_set))

    disabled_lines: dict[int, frozenset[str]] = {}
    for line_no in range(1, total_lines + 1):
        for action, rule_set in events.get(line_no, ()):
            if action == "disable":
                active.update(rule_set)
            elif action == "enable":
                if "*" in rule_set:
                    active.clear()
                else:
                    active.difference_update(rule_set)
            elif action == "disable-next-line":
                next_line_only.setdefault(line_no + 1, set()).update(rule_set)

        combined = set(active)
        combined.update(next_line_only.get(line_no, ()))
        if combined:
            disabled_lines[line_no] = frozenset(combined)

    return SuppressionState(disabled_lines=disabled_lines)


def _is_table_separator_line(line: str) -> bool:
    stripped = line.strip()
    if "|" not in stripped or "-" not in stripped:
        return False
    return bool(re.fullmatch(r"\|?[\s:]*-{2,}[\s:]*(?:\|[\s:]*-{2,}[\s:]*)+\|?", stripped))


def _is_table_row_line(line: str) -> bool:
    stripped = line.strip()
    return stripped.count("|") >= 2 or (stripped.startswith("|") and stripped.endswith("|"))


def _mask_markdown(text: str, *, ignore_tables: bool) -> tuple[str, set[int]]:
    """Mask Markdown syntax while preserving exact character offsets and newlines.

    Returns (masked_text, structural_break_lines) where structural_break_lines contains
    0-based line indices that begin a standalone structural unit (headings, list items,
    fenced/table boundaries).
    """
    chars = list(text)
    structural_breaks: set[int] = set()

    # 1. YAML frontmatter at very start of document.
    fm_match = re.match(
        r"\A---[ \t]*\r?\n.*?\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", text, re.DOTALL
    )
    if fm_match:
        _mask_span(chars, fm_match.start(), fm_match.end())

    # 2. Process line-oriented block structures: fenced code blocks, tables, ref links,
    #    headings, blockquotes, list bullets, and horizontal rules.
    raw_lines = text.splitlines(keepends=True)
    line_offsets: list[int] = []
    pos = 0
    for ln in raw_lines:
        line_offsets.append(pos)
        pos += len(ln)

    in_fence = False
    fence_char = ""
    fence_len = 0

    for line_idx, raw_line in enumerate(raw_lines):
        start = line_offsets[line_idx]
        line_no_nl = raw_line.rstrip("\r\n")
        end = start + len(line_no_nl)
        stripped = line_no_nl.lstrip(" \t")

        # Skip lines already masked by frontmatter
        if chars[start:end] and all(c == " " for c in chars[start:end]):
            continue

        # Fenced code blocks (``` or ~~~)
        fence_match = re.match(r"^([`~]{3,})(.*)$", stripped)
        if not in_fence and fence_match:
            in_fence = True
            fence_char = fence_match.group(1)[0]
            fence_len = len(fence_match.group(1))
            _mask_span(chars, start, end)
            structural_breaks.add(line_idx)
            continue
        if in_fence:
            _mask_span(chars, start, end)
            structural_breaks.add(line_idx)
            if re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}[ \t]*$", stripped):
                in_fence = False
            continue

        # Markdown horizontal rules (---, ***, ___)
        if re.fullmatch(r"(?:[-*_][ \t]*){3,}", stripped):
            _mask_span(chars, start, end)
            structural_breaks.add(line_idx)
            continue

        # Reference link definitions: [label]: https://...
        if re.match(r"^\[[^\]]+\]:[ \t]+\S+", stripped):
            _mask_span(chars, start, end)
            structural_breaks.add(line_idx)
            continue

        # Markdown tables (header + separator + body rows)
        if ignore_tables and _is_table_separator_line(line_no_nl):
            _mask_span(chars, start, end)
            structural_breaks.add(line_idx)
            # Also mask header row immediately above separator if present
            if line_idx > 0 and _is_table_row_line(raw_lines[line_idx - 1].rstrip("\r\n")):
                prev_start = line_offsets[line_idx - 1]
                prev_end = prev_start + len(raw_lines[line_idx - 1].rstrip("\r\n"))
                _mask_span(chars, prev_start, prev_end)
                structural_breaks.add(line_idx - 1)
            continue

        if ignore_tables and line_idx > 0 and (line_idx - 1) in structural_breaks:
            prev_raw = raw_lines[line_idx - 1].rstrip("\r\n")
            if (
                _is_table_separator_line(prev_raw) or _is_table_row_line(prev_raw)
            ) and _is_table_row_line(line_no_nl):
                _mask_span(chars, start, end)
                structural_breaks.add(line_idx)
                continue

        # Strip leading blockquote markers '>'
        cursor = start
        while cursor < end and chars[cursor] in " \t>":
            if chars[cursor] == ">":
                chars[cursor] = " "
            cursor += 1

        # ATX headings: '# Title'
        rest = "".join(chars[cursor:end])
        heading_match = re.match(r"^(#{1,6})([ \t]+|$)", rest)
        if heading_match:
            _mask_span(chars, cursor, cursor + len(heading_match.group(1)))
            # Strip optional closing hashes
            close_match = re.search(r"[ \t]+#+[ \t]*$", rest)
            if close_match:
                _mask_span(chars, cursor + close_match.start(), end)
            structural_breaks.add(line_idx)
            structural_breaks.add(line_idx + 1)
            continue

        # List item prefixes (- , * , + , 1. , 1) ) and task checkboxes [x]
        list_match = re.match(r"^(?:[-*+]|\d+[.)])[ \t]+(?:\[[ xX]\][ \t]+)?", rest)
        if list_match:
            _mask_span(chars, cursor, cursor + list_match.end())
            structural_breaks.add(line_idx)

    intermediate = "".join(chars)

    # 3. HTML comments <!-- ... -->
    for m in re.finditer(r"<!--.*?-->", intermediate, re.DOTALL):
        _mask_span(chars, m.start(), m.end())

    intermediate = "".join(chars)

    # 4. Inline code spans (supports single and multi-backtick spans)
    for m in re.finditer(r"(`+)(?!`)(.*?)(?<!`)\1(?!`)", intermediate, re.DOTALL):
        _mask_span(chars, m.start(), m.end())

    intermediate = "".join(chars)

    # 5. Images ![alt](url) -> mask entirely
    for m in re.finditer(r"!\[[^\]]*\]\([^)]+\)", intermediate):
        _mask_span(chars, m.start(), m.end())

    intermediate = "".join(chars)

    # 6. Inline links [label](url) -> keep label, mask brackets and (url)
    for m in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", intermediate):
        chars[m.start()] = " "
        close_bracket = m.start() + 1 + len(m.group(1))
        _mask_span(chars, close_bracket, m.end())

    intermediate = "".join(chars)

    # 7. Reference-style links [label][ref] -> keep label
    for m in re.finditer(r"\[([^\]]+)\]\[[^\]]*\]", intermediate):
        chars[m.start()] = " "
        close_bracket = m.start() + 1 + len(m.group(1))
        _mask_span(chars, close_bracket, m.end())

    intermediate = "".join(chars)

    # 8. Autolinks <https://...> and bare URLs
    for m in re.finditer(r"<https?://[^>]+>|https?://\S+", intermediate):
        _mask_span(chars, m.start(), m.end())

    intermediate = "".join(chars)

    # 9. HTML tags <tag ...> and </tag>
    for m in re.finditer(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s+[^<>]*)?/?>", intermediate):
        _mask_span(chars, m.start(), m.end())

    intermediate = "".join(chars)

    # 10. Emphasis wrappers (**bold**, __bold__, *italic*, _italic_, ~~strike~~)
    for pattern in (
        r"(\*\*|__|~~)(?=\S)(.+?)(?<=\S)\1",
        r"(?<!\w)(\*|_)(?=\S)([^*\n_]+?)(?<=\S)\1(?!\w)",
    ):
        for m in re.finditer(pattern, intermediate):
            marker_len = len(m.group(1))
            _mask_span(chars, m.start(), m.start() + marker_len)
            _mask_span(chars, m.end() - marker_len, m.end())
        intermediate = "".join(chars)

    return "".join(chars), structural_breaks


def _is_sentence_terminator(text: str, dot_idx: int) -> bool:
    """Return True if punctuation at dot_idx terminates a sentence."""
    ch = text[dot_idx]
    if ch in "!?":
        return True
    if ch != ".":
        return False

    # Ellipsis (...)
    if dot_idx + 1 < len(text) and text[dot_idx + 1] == ".":
        return False
    if dot_idx > 0 and text[dot_idx - 1] == ".":
        return False

    # Decimal number or version (e.g., 3.14 or v1.2)
    if (
        dot_idx > 0
        and dot_idx + 1 < len(text)
        and text[dot_idx - 1].isdigit()
        and text[dot_idx + 1].isdigit()
    ):
        return False

    # Next non-quote/closing-paren char must be whitespace or end-of-text
    look = dot_idx + 1
    while look < len(text) and text[look] in "\"')]}":
        look += 1
    if look < len(text) and not text[look].isspace():
        return False

    # Check preceding word for abbreviations or single initials (e.g., "J. Smith", "e.g.")
    word_start = dot_idx
    while word_start > 0 and (text[word_start - 1].isalpha() or text[word_start - 1] == "."):
        word_start -= 1
    preceding = text[word_start:dot_idx].lower().strip(".")
    if preceding in ABBREVIATIONS:
        return False
    # Multi-part abbreviation like e.g. or i.e. or u.s.
    if "." in text[word_start:dot_idx] and len(preceding.replace(".", "")) <= 3:
        return False
    # Single-letter initial followed by capitalized name (e.g., "A. Turing")
    if len(preceding) == 1 and preceding.isalpha():
        next_alpha = look
        while next_alpha < len(text) and text[next_alpha].isspace():
            next_alpha += 1
        if next_alpha < len(text) and text[next_alpha].isupper():
            return False

    return True


def _extract_paragraphs(
    masked_text: str, line_starts: tuple[int, ...], structural_breaks: set[int]
) -> list[tuple[int, int]]:
    """Return list of (start_offset, end_offset) spans for prose blocks/paragraphs."""
    lines = masked_text.splitlines(keepends=True)
    blocks: list[tuple[int, int]] = []
    block_start: int | None = None
    block_end: int = 0

    for line_idx, line in enumerate(lines):
        start = line_starts[line_idx]
        end = start + len(line)
        is_blank = not line.strip()

        if is_blank:
            if block_start is not None:
                blocks.append((block_start, block_end))
                block_start = None
            continue

        if line_idx in structural_breaks and block_start is not None:
            blocks.append((block_start, block_end))
            block_start = None

        if block_start is None:
            block_start = start
        block_end = end

    if block_start is not None:
        blocks.append((block_start, block_end))

    return blocks


def _split_block_into_sentences(
    masked_text: str,
    block_start: int,
    block_end: int,
    paragraph_index: int,
    line_starts: tuple[int, ...],
) -> list[SentenceInfo]:
    """Split a paragraph block into SentenceInfo records with exact source coordinates."""
    sentences: list[SentenceInfo] = []
    seg_start = block_start

    def _finalize(raw_start: int, raw_end: int) -> None:
        chunk = masked_text[raw_start:raw_end]
        stripped_left = len(chunk) - len(chunk.lstrip())
        stripped_right = len(chunk) - len(chunk.rstrip())
        s_start = raw_start + stripped_left
        s_end = raw_end - stripped_right
        if s_start >= s_end:
            return
        segment = masked_text[s_start:s_end]
        words: list[WordToken] = []
        syllables = 0
        for wm in WORD_RE.finditer(segment):
            w_start = s_start + wm.start()
            w_end = s_start + wm.end()
            w_text = wm.group(0)
            w_line_idx = max(0, bisect.bisect_right(line_starts, w_start) - 1)
            w_line = w_line_idx + 1
            w_col = w_start - line_starts[w_line_idx] + 1
            words.append(
                WordToken(
                    text=w_text,
                    lower=w_text.lower(),
                    start=w_start,
                    end=w_end,
                    line=w_line,
                    col=w_col,
                )
            )
            syllables += count_syllables(w_text)

        if not words:
            return

        line_idx = max(0, bisect.bisect_right(line_starts, s_start) - 1)
        line = line_idx + 1
        col = s_start - line_starts[line_idx] + 1
        normalized_text = " ".join(segment.split())
        sentences.append(
            SentenceInfo(
                text=normalized_text,
                start=s_start,
                end=s_end,
                line=line,
                col=col,
                paragraph_index=paragraph_index,
                words=tuple(words),
                syllable_count=syllables,
            )
        )

    i = block_start
    while i < block_end:
        ch = masked_text[i]
        if ch in ".!?" and _is_sentence_terminator(masked_text, i):
            end_pos = i + 1
            while end_pos < block_end and masked_text[end_pos] in "\"')]}!?":
                end_pos += 1
            _finalize(seg_start, end_pos)
            seg_start = end_pos
            i = end_pos
            continue
        i += 1

    if seg_start < block_end:
        _finalize(seg_start, block_end)

    return sentences


def parse_document(text: str, *, ignore_tables: bool = True) -> ParsedDocument:
    """Parse Markdown or plain text into sentences, coordinates, and suppression state."""
    line_starts = _compute_line_starts(text)
    suppressions = _extract_suppressions(text, line_starts)
    masked_text, structural_breaks = _mask_markdown(text, ignore_tables=ignore_tables)
    blocks = _extract_paragraphs(masked_text, line_starts, structural_breaks)

    all_sentences: list[SentenceInfo] = []
    paragraph_index = 0
    for b_start, b_end in blocks:
        sents = _split_block_into_sentences(
            masked_text, b_start, b_end, paragraph_index, line_starts
        )
        if sents:
            all_sentences.extend(sents)
            paragraph_index += 1

    return ParsedDocument(
        raw_text=text,
        masked_text=masked_text,
        line_starts=line_starts,
        sentences=tuple(all_sentences),
        paragraph_count=paragraph_index,
        suppressions=suppressions,
    )
