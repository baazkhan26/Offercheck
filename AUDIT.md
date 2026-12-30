# OfferCheck V6, Phase 1: audit and foundation

## Architecture as found (V5)
- **Frontend:** one page, `static/index.html` (plain HTML, CSS, JavaScript).
- **Backend:** FastAPI, one route, `POST /api/check`, text of 30 to 5,000 characters.
- **Database:** none. The only storage is an in-memory cache of Produck replies (200 entries).
- **AI:** Gemini (`GEMINI_MODEL`, with `GEMINI_FALLBACK_MODEL`) for one extraction prompt and one summary prompt, in `extract.py`.
- **External checks:** Produck MCP server (`execute` tool): Exa search, Firecrawl scrape, GLEIF records.

## Risk score
Fixed points in `scoring.py`, added up once per signal type:

| Signal | Points | Found by |
|---|---|---|
| Money requested | 50 | AI or pattern rules |
| OTP, password or PIN | 50 | AI or pattern rules |
| Task for money | 40 | pattern rules |
| Email or link not on the official website | 20 | domain comparison |
| Scam report (only if another sign exists) | 20 | web search |
| Free email address | 15 | pattern match |
| Selected without interview | 15 | AI or pattern rules |
| Chat app | 15 | pattern rules |
| Shortened link | 15 | pattern rules |

High is 50 or more, Medium 20 to 49, Low under 20. "Confidence" is Good only if there is a company name, the AI read the message and all three company checks ran. The urgency signal in the original brief was removed in an earlier commit.

## Existing functionality (all preserved)
Message analysis with rule backup, contact and link extraction, official website search and read, scam report search, company record lookup, domain comparison, scoring, AI summary with plain fallback, list of passed, failed and not-run checks, two sample buttons, phone layout.

## Architecture now
    main.py                     route and order of steps
    verification/
      text_analysis.py          AI facts, pattern rules, contacts, company name
      recruiter.py              sender checks (free email only, so far)
      company.py                website, scam reports, company record
      links.py                  email and link domains
      risk.py                   combines results (points stay in scoring.py)
      result.py                 ModuleResult: module, signals, checks, data, ok
      base.py                   a crashing module becomes "could not check"
      log.py                    logs step, error type and location, never message text
`extract.py`, `produck.py`, `rules.py`, `scoring.py` and the page are unchanged.

A new check is a module that returns a `ModuleResult`, called from `main.analyse`.

## Changes in behaviour
- Odd replies from search or website reading caused a 500 error. They no longer do.
- Failures are now logged.
- Duplicated wording for the AI and rule signals is now one table.

With fake services, 4,000 random scenarios gave identical responses and identical summary prompts before and after. 25 tests pass (18 old, 7 new). Not run against live Gemini or Produck.

## Bugs found, not fixed (fixing them changes results)
1. A fee or OTP demand is ignored by the pattern rules if the sentence has "do not" or "will not" anywhere. "Do not miss this chance, pay the registration fee of Rs 999" is not flagged by the rules.
2. "There is no interview fee." is flagged as "selected without interview".
3. A missing space ("today.In two days") is read as a link and can add 20 points.
4. Any ending counts as official: `google.xyz` is accepted as Google's website.
5. The page gives up after 150 seconds, but the worst case on the server is over 200.
6. No rate limit, so a public demo link could use up credits and Gemini quota.

## Housekeeping
- `test_produck.py` (uncommitted) repeats the job of `test_services.py`.
- `PROGRESS.md` still describes the REST API; the app now uses MCP.

## Remaining phases
Only Phase 1 has been specified. Phases 2 onward are still needed.
