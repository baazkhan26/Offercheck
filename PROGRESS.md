# OfferCheck progress

## Current phase
1 (test services): script written, NOT yet run against Produck.

## Works
- Script handles a missing key and network errors.

## Fails
- From the authoring sandbox only: `curl: (6) Could not resolve host: agentic.tryproduck.com`

## Route IDs and parameters
None confirmed yet.

## Run
    pip install -r requirements.txt
    cp .env.example .env   # then add keys
    python test_services.py discover

## Next step
Read discovery.json, write one body.json each for search, website read and company
lookup from the route schemas, then run `python test_services.py call body.json`.
Record results here. Do not start phase 2 without approval.
