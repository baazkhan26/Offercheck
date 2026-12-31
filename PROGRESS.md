# OfferCheck progress

## Current phase
1 (test services): COMPLETE. All three jobs tested and verified against Produck REST API.

## Works
- `GET /services` returns 200 with 55 providers.
- Web search: `exa:post:/search` (`auth_policy=instant`) returns 200 (`tavily:post:/search` is also `instant`).
- Website read: `firecrawl:post:/scrape` (`auth_policy=instant`) returns 200.
- Company lookup: `gleif:get:/lei-records` (`auth_policy=public`) returns 200.

## Fails / Needs provider key
- `companyenrich` (`companyenrich:post:/v2/companies/search`, `companyenrich:get:/v2/companies/enrich`): `auth_policy=managed` / `connect_required` (requires provider key); fell back to `gleif:get:/lei-records`.
- `tavily:post:/extract` and `exa:post:/contents`: `auth_policy=managed` / `connect_required` (require provider keys).

## Route IDs and parameters
- Web search (`body_search.json`): `route_id: "exa:post:/search"`, `body: {"query": "<string>", "numResults": <int>}`
  - Response: `body.requestId`, `body.resolvedSearchType`, `body.results[]` (`id`, `title`, `url`), `body.searchTime`, `latency_ms`
- Website read (`body_read.json`): `route_id: "firecrawl:post:/scrape"`, `body: {"url": "<uri>", "formats": ["markdown"]}`
  - Response: `body.data.markdown` (plus `metadata` / `links` if requested)
- Company lookup (`body_company.json`): `route_id: "gleif:get:/lei-records"`, `query: {"filter[entity.legalName]": "<string>", "page[size]": <int>}`
  - Response: `body.meta` (`goldenCopy`, `pagination`), `body.links`, `body.data[]` (`type`, `id`, `attributes.lei`, `attributes.entity.legalName.name`, `attributes.entity.legalAddress`, `attributes.entity.status`, `attributes.entity.jurisdiction`)

## Run
    pip install -r requirements.txt
    cp .env.example .env   # then add keys
    python test_services.py discover
    python test_services.py call body_search.json
    python test_services.py call body_read.json
    python test_services.py call body_company.json

## Phase 2 (backend)
Written: produck.py, extract.py, scoring.py, main.py, tests/, live_test.py.
Unit tests pass with fake services. NOT yet run against live Produck or Gemini.

## Next step
    pip install -r requirements.txt
    python -m pytest -q
    python live_test.py
Report both JSON results. Do not start phase 3 without approval.

## Phase 3 (page)
static/index.html added. 5 tests pass; page checked at phone width with fake services.
Next: run both samples live in the browser (uvicorn main:app), report results. Then phase 4.

## Phase 4
UI redesign, input error fixes, README.md, WRITEUP.md. Next: live retest, push to public GitHub, record demo.

## V6 Phase 1 (audit and foundation)
Done. Checks moved into `verification/` (see AUDIT.md). The app calls Produck through MCP (`produck.py`), not REST.
25 tests pass with fake services; same responses as V5 in 4,000 fake scenarios. NOT run live.
Run: `python -m uvicorn main:app`. Tests: `python -m pytest -q`.
Next: run `python live_test.py`, then wait for the V6 Phase 2 specification. Known bugs are listed in AUDIT.md.

## V6 Phase 2 (company identity verification)
Done. New: verification/domains.py, identity.py, registry.json, tests/test_identity.py, live_test_identity.py; a "Company identity" section on the page.
56 tests pass with fake services. NOT run live. Two things to confirm live:
1. Exa `includeDomains: ["wikipedia.org"]` returns the company article.
2. Firecrawl's markdown of a Wikipedia infobox matches INFOBOX_SITE in verification/company.py (expects `Website | ...url`).
If either fails, unlisted companies show "unknown" rather than "verified".
Next: `python live_test_identity.py` (uses credits), then wait for the Phase 3 specification.

## V6 Phase 3: job vacancy verification
`verification/vacancy.py`, `job_verification` in the reply, page section. Official careers portal only; no risk points.
Tested with fake services only. Next: live check that Exa `includeDomains` returns portal vacancy pages. Wait for the next phase.

## V6 Phase 4: recruiter and contact verification
`verification/contacts.py`, `contact_verification` in the reply, page section. No risk points.
Fake-service tests only. Next: live check of the on-site name and agency searches. Wait for the next phase.

## V6 Phase 5: AI scam pattern analysis
`verification/patterns.py`, `pattern_analysis` in the reply. Two high/high indicators lift Low to Medium; points unchanged.
AI judgement is untested: run `python live_test_patterns.py`. Wait for the next phase.

## V6 Phase 6: URL analysis
`verification/urls.py`, `url_analysis` in the reply. Redirects opt-in (URL_FOLLOW_REDIRECTS=1, via Firecrawl; `metadata.url` unverified live).
Threat intelligence and domain registration are stubs returning unavailable: discover Produck routes, inspect schemas, then fill `threat_lookup` and `registration_lookup`.

## V6 Phase 7: risk engine and dashboard
`verification/engine.py` now sets risk (Low/Moderate/High/Critical), score, verdict and confidence_score.
Fake-service tests only. No phase has had a live run yet.

## V6 Phase 9: evidence-aware detection
`verification/evidence.py`, four states, authenticity_confidence, limited warning. Regression offers in evaluation/regression.json are STAND-INS; get the user's five.

## V6 Phase 10: live check timeline
`verification/timeline.py`, POST /api/check/stream (NDJSON). Domain age has no Produck route. Not run live or viewed in a browser.
