# Riri

**Riri** is a 100% open-source, **zero-cost** AI Personal-Brand & Launch Engine. Turn any GitHub `README.md`, research paper, or project note into hook-first, platform-native content for **Hacker News (Show HN), X, Threads, LinkedIn, Instagram, YouTube Shorts, and Dev.to/Hashnode**.

## Why Riri?
- **Zero Cost:** Uses local **Ollama** models (`llama3.2`, `qwen2.5`, `mistral`) — no paid API keys required.
- **Tailored to You:** Reads your `profile.json` (voice, niche, style) so posts sound like *you*, not generic AI.
- **Multi-Platform:** Generates native drafts for every major builder & social platform in one command.

## Quick Start

```bash
git clone https://github.com/mohammedishaqj/riri.git
cd riri

# Generate launch drafts (uses local Ollama if running, or offline templates)
python3 riri.py launch --title "env-guard" --source README.md

# Auto-publish drafts via n8n/Make/Zapier webhook or Dev.to API
export RIRI_WEBHOOK_URL="https://your-n8n-webhook-url"
python3 riri.py publish --dir output
```

## Run Tests

```bash
python3 -m unittest discover -v
```

## License
MIT
