# brand-voice-model

Brand voice analysis with tone detection, formality scoring, and consistency checking

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your credentials
python main.py
```


## Tools

- **analyze_tone** — Analyze text tone and formality
- **check_consistency** — Check brand voice consistency across texts

## Docker

```bash
docker build -t brand-voice-model .
docker run -p 8080:8080 --env-file .env brand-voice-model
```

## Health Check

```bash
curl http://localhost:8080/health
```

## API

Connect via MCP protocol:
- **SSE endpoint:** `http://localhost:8080/sse`
- **Message endpoint:** `http://localhost:8080/message`

## License

MIT
