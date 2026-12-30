# OfferCheck test report (V6 Phase 8, 31 December 2026)

## Read this first
These figures cover **offline mode only**: Gemini and Produck unavailable, so only rules, domain checks, URL checks and the risk engine ran. They are not the accuracy of the full system, which has not been run live.
The 30 cases were written by the agent that built the features, and some rule fixes were made after seeing the misses. The "after" figures are therefore optimistic. Flagged means verdict Suspicious.

## Module tests (fake services)
| Test file | Tests |
|---|---|
| tests/test_contacts.py | 8 |
| tests/test_engine.py | 5 |
| tests/test_foundation.py | 7 |
| tests/test_identity.py | 31 |
| tests/test_patterns.py | 2 |
| tests/test_real_cases.py | 2 |
| tests/test_rules_fixes.py | 6 |
| tests/test_scoring.py | 16 |
| tests/test_urls.py | 16 |
| tests/test_vacancy.py | 8 |

All pass. Integrated tests run the whole API with fake services.

## Before the fixes
Mode: offline (no AI, no web); 30 cases (17 scam, 13 genuine)

| | Flagged | Not flagged |
|---|---|---|
| Scam | 10 | 7 |
| Genuine | 0 | 13 |

- Accuracy: 76.7%
- Precision: 100.0%
- Recall: 58.8%
- F1: 74.1%
- False positive rate: 0.0%
- False negative rate: 41.2%

- MISSED [real-name fabricated] score 0: Accenture has approved your profile. To activate payroll, reply with your bank PIN and OTP today.
- MISSED [assessment link] score 15: Complete your online assessment within one hour: http://192.0.2.10/test/login or lose the role.
- MISSED [assessment link] score 15: Download the assessment tool from https://files.example/assessment.apk and install it on your phone.
- MISSED [unrealistic pay] score 0: Freshers: Rs 2,00,000 per month for two hours of light typing. Seats are limited, reply now.
- MISSED [missing information] score 0: Selected! Pay Rs 999 today.Do not miss this chance.
- MISSED [expired vacancy] score 0: The Data Analyst vacancy is reopened only for you. Do not delay, pay Rs 1,500 to hold it.
- MISSED [agency] score 0: Our placement agency guarantees a job. We will not share your offer until you pay Rs 3,000.

## After the fixes
Mode: offline (no AI, no web); 30 cases (17 scam, 13 genuine)

| | Flagged | Not flagged |
|---|---|---|
| Scam | 16 | 1 |
| Genuine | 0 | 13 |

- Accuracy: 96.7%
- Precision: 100.0%
- Recall: 94.1%
- F1: 97.0%
- False positive rate: 0.0%
- False negative rate: 5.9%

- MISSED [unrealistic pay] score 0: Freshers: Rs 2,00,000 per month for two hours of light typing. Seats are limited, reply now.

## Changes
- A negation no longer cancels a fee demand in a later clause ("do not delay, pay…", "…until you pay").
- "No interview fee" is no longer read as no interview; "today.In" is no longer read as a link.
- "Reply with your PIN" counts as a credential request.
- IP-address and downloadable-file links score 25 instead of 15.
- Vacancy and contact lookups now run together. The verdict threshold is unchanged.

## Performance
Offline, a check takes milliseconds, which says nothing about real latency. Live time per step and failing APIs: **not measured**.
By design, the slow parts are up to three Gemini calls and several searches and page reads. Time them with `python evaluation/evaluate.py --live`.

## Unreliable or unproven evidence
- Exa `includeDomains`, the Wikipedia infobox pattern and Firecrawl `metadata.url` are unconfirmed live.
- A website found by name match only is unconfirmed.
- Agency and recruiter-name checks read search excerpts only.

## Known limitations
- Unrealistic pay is only caught by the AI step.
- No threat intelligence or domain registration source is connected.
- Redirect checking is off by default.
- Vacancy, agency and expired-job accuracy is not measured: offline mode cannot reach them.
- No rate limit on `/api/check`.
- The dashboard has not been checked in a browser.

## Recommended next steps
1. Run the live evaluation and record timings and failures.
2. Add cases written by other people, kept unseen while tuning, including real genuine messages with personal details removed.
3. Connect threat intelligence through Produck, then add rate limiting and an overall time limit.
