# prose-lint-style

Deterministic technical-writing and editorial linter for Markdown and plain text. It catches overused AI phrases, em-dash overuse, passive-voice clusters, filler hedges, repetitive sentence openers, flat sentence-length rhythm, and high reading-grade complexity with zero runtime dependencies.

## Why prose-lint-style

Documentation, READMEs, RFCs, and engineering posts degrade in predictable ways: boilerplate phrases creep in, em-dashes pile up, sentences settle into a flat rhythm, and qualifiers dilute direct claims. `prose-lint` runs deterministic checks offline in Python 3.10+ (stdlib only) so you can enforce editorial quality locally and in CI without calling external APIs or models.

## Architecture

```text
  Markdown / Text / stdin
             |
             v
  +-----------------------+     strips frontmatter, fenced code, inline code,
  |  Offset-Preserving    |---> HTML tags, tables, links; tracks exact 1-based
  |  Parser (parser.py)   |     (line, col) offsets and inline suppressions
  +-----------------------+
             |
             v
  +-----------------------+     computes FK grade, reading ease, sentence CV,
  |  Rule Engine          |---> burstiness, passive ratio, hedge density, and
  |  (rules.py, engine.py)|     evaluates PL001-PL007 under .proselint.toml
  +-----------------------+
             |
             v
  +-----------------------+     table | json | compact | github annotations
  |  Reporters & CI Gate  |---> exit 0 (pass), 1 (gate failed), 2 (usage/IO)
  |  (reporter.py, cli.py)|
  +-----------------------+
```

## Installation

Install directly from GitHub (Python 3.10+ required, zero third-party runtime dependencies):

```bash
pip install git+https://github.com/amanhammadK/prose-lint-style.git
```

For local development:

```bash
git clone https://github.com/amanhammadK/prose-lint-style.git
cd prose-lint-style
pip install -e .
```

## Built-In Rules

| ID | Slug | Default | What It Checks |
| --- | --- | --- | --- |
| `PL001` | `ai-cliche` | `ERROR` | Overused AI phrases (`delve into`, `in today's fast-paced world`, `tapestry`, `game-changer`, `leverage seamlessly`) plus custom entries |
| `PL002` | `em-dash-overuse` | `WARNING` | Multiple em-dashes per sentence and excess document em-dash density (`—` and prose `--`, ignoring CLI flags like `--format`) |
| `PL003` | `passive-voice-cluster` | `WARNING` | Consecutive passive-voice sentences and elevated document passive ratio |
| `PL004` | `hedge-word-bloat` | `WARNING` | Verbose fillers (`at this point in time`, `due to the fact that`), stacked hedges per sentence, and high hedge density |
| `PL005` | `repetitive-opener` | `WARNING` | Consecutive sentences starting with the same word and paragraphs dominated by one opener |
| `PL006` | `sentence-monotony` | `WARNING` | Low sentence-length coefficient of variation (CV), burstiness, and uniform-length sliding windows |
| `PL007` | `reading-complexity` | `INFO` | Flesch-Kincaid Grade Level outside target bounds and overly long sentences |

## Quick Start

Lint a file or directory:

```bash
prose-lint check docs/ README.md
```

Sample output on a draft post:

```text
FILE     | LOC  | RULE  | SEV     | MESSAGE
---------+------+-------+---------+------------------------------------------------------------
draft.md | 1:1  | PL001 | ERROR   | Overused AI-cliche phrase 'In today's fast-paced world'.
draft.md | 1:34 | PL001 | ERROR   | Overused AI-cliche phrase 'delve into'.
draft.md | 2:19 | PL002 | WARNING | Em-dash density is 47.6/1k words (2 total, max 2.0/1k).
draft.md | 3:1  | PL004 | WARNING | Verbose filler phrase 'Due to the fact that'.

FILE     | WORDS | SENTS | FK_GRADE | AVG_W | CV   | PASSIVE | HEDGES | EM_DASH
---------+-------+-------+----------+-------+------+---------+--------+--------
draft.md | 42    | 3     | 11.4     | 14.0  | 0.21 | 33%     | 7.1%   | 2

Summary: 1 file(s), 4 finding(s) (2 error, 2 warning, 0 info).
```

Check stdin in a pipeline and emit JSON:

```bash
cat post.md | prose-lint check - --format json --fail-on warning
```

Print readability and rhythm metrics without diagnostics:

```bash
prose-lint metrics README.md docs/
```

Generate a starter `.proselint.toml` file:

```bash
prose-lint init
```

## Configuration (`.proselint.toml`)

`prose-lint` automatically discovers `.proselint.toml` by walking upward from the target file or current working directory. Pass `--config PATH` for an explicit file or `--no-config` to ignore on-disk configuration.

```toml
fail_on = "error"  # error | warning | info | none
ignore_tables = true
extensions = [".md", ".markdown", ".txt", ".rst"]
extra_cliches = ["circle back"]
allow_phrases = []
extra_hedges = []

[rules]
PL001 = "error"
PL002 = "warning"
PL003 = "warning"
PL004 = "warning"
PL005 = "warning"
PL006 = "warning"
PL007 = "info"

[thresholds]
max_em_dashes = 0
max_em_dashes_per_1k_words = 2.0
max_em_dashes_per_sentence = 1
passive_cluster_min = 2
max_passive_ratio = 0.25
max_hedge_ratio = 0.03
max_hedges_per_sentence = 2
max_consecutive_openers = 2
min_sentence_cv = 0.25
max_grade_level = 14.0
max_sentence_words = 35
```

### Inline Suppressions

Suppress specific rules on a single line or block using standard HTML comments:

```markdown
<!-- prose-lint: disable-next-line PL001 -->
Quoted third-party text goes here.

<!-- prose-lint: disable PL003, PL007 -->
Dense legal or archival excerpt.
<!-- prose-lint: enable PL003, PL007 -->
```

## CLI Reference

| Subcommand | Key Flags | Description |
| --- | --- | --- |
| `prose-lint check [PATHS...]` | `-f/--format {table,json,compact,github}`, `-c/--config`, `--no-config`, `--fail-on {error,warning,info,none}`, `--select`, `--ignore`, `--max-em-dashes`, `--max-grade`, `--strict`, `--no-metrics` | Lint files, directories, or stdin (`-`) and apply CI exit gate |
| `prose-lint metrics [PATHS...]` | `-f/--format {table,json}`, `-c/--config`, `--no-config` | Report word count, FK grade, reading ease, sentence CV, burstiness, passive ratio, hedge density, and em-dash count |
| `prose-lint rules` | `-f/--format {table,json}` | Print the full built-in rule catalog |
| `prose-lint init` | `-o/--output`, `--force` | Write a commented `.proselint.toml` template |

Exit codes:

- `0`: All targets passed the configured `--fail-on` threshold.
- `1`: One or more findings met or exceeded the `--fail-on` threshold.
- `2`: Invalid CLI arguments, malformed `.proselint.toml`, or unreadable path.

## Development

Run formatting, static checks, and the test suite locally:

```bash
ruff format --check src tests
ruff check src tests
pytest -q
```

## License

MIT. See [LICENSE](LICENSE).
