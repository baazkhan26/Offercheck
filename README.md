# OfferCheck

Students get job and internship messages that may be scams. Paste one in and OfferCheck shows a risk level, the warning signs, source links for web findings and every check that ran or could not run.

## Run
    pip install -r requirements.txt
    cp .env.example .env      # Windows: copy. Add your keys.
    python -m uvicorn main:app
Open http://127.0.0.1:8000. Tests: `python -m pytest -q`.

## How it works
1. Gemini extracts facts from the message.
2. Through Produck's MCP server (`execute` tool, running `produck.call`):

| Job | Route |
|---|---|
| Find the official website and scam reports | `exa:post:/search` |
| Read the website | `firecrawl:post:/scrape` |
| Company record | `gleif:get:/lei-records` |

3. Fixed Python rules score the findings: payment request 50, OTP/password/PIN 50, domain mismatch 20, scam report 20, free email 15, no interview 15, task-for-money 40, chat app 15, short link 15. Pattern rules back up Gemini if it fails. Each result also shows how much evidence is behind it. Low is under 20, Medium 20 to 49, High 50 or more.
4. Gemini summarises only those findings.

CompanyEnrich needed its own provider key, so company records come from GLEIF.

## Company identity
Each result has a `company_verification` block: whether the company is documented, its website, careers page and email domains with evidence links and times, and a verdict for every sender domain (verified, mismatched, unknown or unavailable).

A domain counts as verified only if it comes from the company's own recruitment guidance (`verification/registry.json`: Google, Amazon, Infosys, TCS, Accenture) or from the website field of the company's Wikipedia article. A name match alone is "unknown". Wikipedia can be edited by anyone, and the registry needs re-checking over time. Lookalike detection is pattern-based and will miss some.

## Code layout
`main.py` runs the steps. Each kind of check is its own module in `verification/`. Points are in `scoring.py`. See `AUDIT.md`.

## Limits
- This is not proof. A careful scam can score Low.
- Warnings about impostors can raise the score of a real company.
- The official website is matched by name, so some companies are not found, and their other domains may be flagged.
- GLEIF lists only entities with an LEI; a missing record adds no points.
- Free-tier Gemini may use submitted text to improve Google's products. Do not paste personal details.
