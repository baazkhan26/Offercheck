# OfferCheck

Evidence-based checking of job and internship messages. Paste a message and watch each check run, then get a verdict, the reasons, and what could not be verified.

Built for the Produck Quackathon. It reports warning signs; it is not proof that anyone is or is not a scammer.

> **Status:** 116 automated tests pass against fake services. The complete app has not yet been verified against live Produck or Gemini.

## How it works

```mermaid
flowchart LR
  U[Browser] -->|POST /api/check/stream, NDJSON| API[FastAPI]
  API --> R[Rules and domain checks]
  API --> G[Gemini API]
  API --> P[produck.py, MCP client]
  P -->|execute| M[Produck MCP server]
  M --> E[Exa search]
  M --> F[Firecrawl scrape]
  M --> L[GLEIF records]
  R & G & E & F & L --> X[Risk engine] --> U
```

## Produck MCP integration
- Endpoint `https://agentic.tryproduck.com/mcp`, Streamable HTTP transport, official `mcp` Python SDK.
- The client calls the MCP tool `execute` with code running `produck.call({...})`, authorised by `PRODUCK_API_KEY`.
- Replies are cached in memory. Routes are fixed; the app does not discover routes at runtime.

| Route | Purpose |
|---|---|
| `exa:post:/search` | Official website, Wikipedia article, scam reports, vacancies on the official careers portal, recruiter and agency claims, phone reports |
| `firecrawl:post:/scrape` | Company site, Wikipedia, vacancy pages, optional redirect check |
| `gleif:get:/lei-records` | Legal entity record |

**Gemini** (called directly over HTTPS) extracts structured facts, finds scam patterns and writes the summary. Every pattern must quote the message, or it is discarded.

## Live timeline
1. **Company domain verification:** company list and lookalike detection, then the official website through Produck. No reputation search.
2. **Recruiter email type:** free provider or company domain (local).
3. **Phone number:** search for public scam reports. This is not an owner or carrier lookup.
4. **Text red flags:** local rules.
5. **Full verification:** company, vacancy, recruiter, AI patterns, links.

Verdicts: Likely scam, Suspicious, Looks legit, Can't confirm.

## Risk engine
- Related findings are grouped into families and counted once (strongest wins).
- Rule points: fee 50, credentials 50, task scam 40, domain mismatch 20, scam report 20, free email 15, chat app 15, short link 15, no interview 15.
- Lookalike domain 35; malicious link 80 (no threat source is connected yet).
- AI-only findings add at most 45.
- Bands: 0–24 Low, 25–49 Moderate, 50–74 High, 75–100 Critical.
- **Authenticity confidence** is separate and counts only verified sender, vacancy, recruiter and URL evidence. A real company name earns nothing.
- Each module reports `VERIFIED`, `FAILED`, `UNKNOWN` or `UNAVAILABLE`.

## API
| Endpoint | Reply |
|---|---|
| `POST /api/check` `{"text": "..."}` (30–5,000 characters) | One JSON assessment |
| `POST /api/check/stream` | One JSON event per line: `steps`, `row`, `done` |

## Code map
| Path | Role |
|---|---|
| `main.py`, `produck.py`, `extract.py` | API, MCP client, Gemini |
| `rules.py`, `scoring.py` | Pattern rules and weights |
| `verification/` | `company`, `domains`, `identity`, `links`, `vacancy`, `contacts`, `patterns`, `urls`, `evidence`, `engine`, `timeline` |
| `static/index.html` | Single-page UI, no build step |
| `tests/`, `evaluation/` | Tests, labelled dataset, report |

## Run
```bash
pip install -r requirements.txt
cp .env.example .env   # PRODUCK_API_KEY, GEMINI_API_KEY, GEMINI_MODEL
python -m uvicorn main:app
```
Tests: `pip install pytest && python -m pytest -q`. Live evaluation (uses credits): `python evaluation/evaluate.py --live`.

## Security
Message text and web pages are treated as untrusted data. The message is not logged, keys stay on the server, page text is inserted as text, and the server never opens submitted links. Redirect checking is opt-in (`URL_FOLLOW_REDIRECTS=1`). The message goes to Gemini; company names, domains, phone numbers and recruiter names may be sent in Produck searches.

## Evaluation
Offline (no AI, no web), on 30 cases written and tuned by the developers: 16 of 17 scams flagged, 0 of 13 genuine flagged. This is optimistic and is not a measure of live accuracy. See `evaluation/REPORT.md`.

## Limitations
- No domain-age, registration or threat-intelligence source.
- A small hand-written company list (`verification/registry.json`) is not read through Produck.
- Unrealistic pay is caught only by the AI step.
- No rate limiting or database.
