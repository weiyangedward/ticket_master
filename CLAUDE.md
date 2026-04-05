# Ticket Master

AI-powered ticket availability monitoring agent. Checks ticketing websites on a schedule and emails when tickets become available.

## Commands

```bash
python3 main.py --config <config_file> run          # start monitoring loop
python3 main.py --config <config_file> check        # single check, no email
python3 main.py --config <config_file> validate-url # check URL is reachable
python3 main.py --config <config_file> test-email   # verify SMTP works
```

## Config files

All configs live in `config/`:

- `config/config_parkguell.yaml` — Park Güell (direct API check)
- `config/config_sagrada.yaml` — Sagrada Família basic entry
- `config/config_sagrada_guided.yaml` — Sagrada Família with guided tour
- `config/config_sagrada_towers.yaml` — Sagrada Família with towers
- `config/config_sagrada_guide_towers.yaml` — Sagrada Família guide + towers

## Architecture

Three check strategies, configured per site under `target:`:

| Strategy | Config key | How it works |
|---|---|---|
| **API check** | `api_check` | Direct HTTP POST to a JSON endpoint; reads a field value |
| **DOM check** | `dom_check` | Playwright loads the page, reads an element's attribute |
| **Claude check** | *(default)* | Playwright scrapes the page; Claude interprets availability |

## Secrets

Stored in `.env` (never committed):
- `ANTHROPIC_API_KEY` — required for Claude-based checks and URL correction
- `SMTP_PASSWORD` — Gmail App Password for email alerts

## Key files

- `agent/config.py` — Pydantic config models; all config validation lives here
- `agent/orchestrator.py` — main poll loop; wires scraper → checker → state → notifier
- `agent/scraper.py` — dual-mode fetcher (httpx static / Playwright dynamic); calendar navigation for react-dates sites
- `agent/api_checker.py` — direct API check (used by Park Güell)
- `agent/dom_checker.py` — Playwright aria-label check (used by Sagrada Família)
- `agent/interpreter.py` — Claude API integration for generic sites
- `agent/state.py` — SQLite state tracking per (url, date); only notifies on false→true transition
- `agent/notifier.py` — SMTP email with HTML + plain text
- `prompts/` — Claude prompt templates for availability check and URL correction
