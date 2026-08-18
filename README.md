# Brand Voice Model

[![License: Commercial](https://img.shields.io/badge/License-Commercial-red.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.3+-blue.svg)](https://www.typescriptlang.org/)
[![MCP Compatible](https://img.shields.io/badge/MCP-Compatible-green.svg)](https://modelcontextprotocol.io/)

Enterprise-grade brand voice analysis platform with tone detection, formality scoring, consistency checking, and style rewriting. Delivered as an MCP server for seamless integration with AI assistants and automation workflows.

## Features

- **Tone Detection** — Analyzes text across 5 tone dimensions: formal, casual, technical, playful, authoritative
- **Formality Scoring** — Quantitative 0–1 formality score with sentence structure analysis
- **Readability Metrics** — Flesch-Kincaid grade level, reading ease, syllable analysis, complex word ratios
- **Brand Alignment** — Validates text against custom brand guidelines (preferred vocabulary, forbidden words, tone requirements)
- **Consistency Checking** — Cross-document consistency scoring across tone, formality, length, and vocabulary
- **Tone Rewriting** — Automated text rewriting to match a target tone with change tracking
- **MCP Server** — Exposed via Model Context Protocol for AI-assisted content workflows
- **Pre-built Profiles** — Corporate, startup, luxury, and friendly voice profiles out of the box

## Architecture

```
brand-voice-model/
├── src/
│   ├── main.py            # Core NLP engine (tone, formality, readability, consistency)
│   ├── mcpServer.ts       # MCP tool definitions and routing
│   ├── starter.ts         # Voice profiles and analysis logic
│   └── index.ts           # Express server with SSE transport
├── inference.py           # HuggingFace model inference (sentiment pipeline)
├── tests/
├── weights/
├── Dockerfile
└── requirements.txt
```

## Installation

### Prerequisites

- Python 3.12+
- Node.js 18+
- pip

### Setup

```bash
# Clone the repository
git clone <repository-url>
cd brand-voice-model

# Install Python dependencies
pip install -r requirements.txt

# Copy environment configuration
cp .env.example .env
# Edit .env with your credentials
```

### Docker

```bash
docker build -t brand-voice-model .
docker run -p 8080:8080 --env-file .env brand-voice-model
```

## Usage

### Start the Server

```bash
python src/main.py
```

The server starts on port `8080` by default.

### Health Check

```bash
curl http://localhost:8080/health
```

### MCP Integration

Connect via SSE:

- **SSE Endpoint:** `http://localhost:8080/sse`
- **Message Endpoint:** `http://localhost:8080/message`

## API

### MCP Tools

#### `analyze_voice`

Analyzes text for brand voice consistency, tone, formality, and violations.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `text` | string | Yes | Text to analyze |
| `profileName` | string | No | Voice profile: `corporate`, `startup`, `luxury`, `friendly` |
| `customProfile` | object | No | Custom profile override |

**Response:**

```json
{
  "text": "Your text here",
  "toneScore": 0.85,
  "formalityScore": 0.72,
  "consistencyScore": 0.91,
  "detectedTone": "formal",
  "matches": ["solutions", "stakeholders"],
  "violations": [],
  "suggestions": [],
  "timestamp": "2026-01-15T10:30:00.000Z"
}
```

#### `validate`

Validates configuration against a profile.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `config` | object | Yes | Configuration to validate |

**Response:**

```json
{
  "valid": true,
  "errors": [],
  "config": {}
}
```

## Voice Profiles

### Pre-built Profiles

| Profile | Tone | Formality Range | Max Exclamations | Max Emoji |
|---------|------|-----------------|------------------|-----------|
| Corporate | Formal | 0.7–1.0 | 0 | 0 |
| Startup | Casual | 0.3–0.6 | 2 | 3 |
| Luxury | Authoritative | 0.6–0.9 | 0 | 0 |
| Friendly | Friendly | 0.2–0.5 | 3 | 5 |

### Custom Profiles

```json
{
  "name": "custom",
  "tone": "formal",
  "formalityRange": [0.6, 0.9],
  "keywords": ["innovative", "solutions"],
  "forbiddenWords": ["cheap", "bargain"],
  "maxExclamationMarks": 1,
  "maxEmoji": 0
}
```

## Analysis Details

### Tone Detection

The model scores text across 5 dimensions using lexical markers and statistical features:

- **Formal** — Legal/business vocabulary, long sentences, high word complexity
- **Casual** — Informal contractions, slang, short sentences
- **Technical** — Domain-specific terminology, high average word length
- **Playful** — Exclamations, emotive language, capitalization patterns
- **Authoritative** — Imperative language, directive vocabulary

### Readability Metrics

| Metric | Description |
|--------|-------------|
| Flesch-Kincaid Grade | U.S. school grade level needed to understand |
| Flesch Reading Ease | 0–100 score (higher = easier to read) |
| Avg Sentence Length | Mean words per sentence |
| Complex Word Ratio | Percentage of words with 3+ syllables |

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PORT` | No | `8080` | Server port |
| `NODE_ENV` | No | `development` | Environment mode |
| `OPENAI_API_KEY` | No | — | LLM API key (if applicable) |
| `LOG_LEVEL` | No | `info` | Logging level |

## Testing

```bash
python -m pytest tests/
```

## License

MIT License. See [LICENSE](LICENSE) for details.
