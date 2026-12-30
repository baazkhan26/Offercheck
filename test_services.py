"""Phase 1: check which Produck services work.

  python test_services.py discover         find routes, save schemas to discovery.json
  python test_services.py call body.json   run one call; body.json is the POST /call body
"""
import json
import os
import sys

import httpx
from dotenv import load_dotenv

BASE_URL = "https://agentic.tryproduck.com/api/v1"
JOBS = {
    "web search": ("search the web", ["exa", "tavily"]),
    "website read": ("scrape a web page and return its content", ["firecrawl", "tavily", "exa"]),
    "company record": ("look up a company by name", ["companyenrich", "gleif"]),
}

load_dotenv()
KEY = os.getenv("PRODUCK_API_KEY", "").strip()


def redact(text):
    return text.replace(KEY, "[key removed]") if KEY else text


def request(client, method, path, **kwargs):
    """Return (ok, data). Failures are returned, never raised."""
    try:
        response = client.request(method, path, **kwargs)
    except httpx.HTTPError as error:
        return False, redact(f"{type(error).__name__}: {error}")
    if response.is_error:
        return False, redact(f"HTTP {response.status_code}: {response.text[:1000]}")
    try:
        return True, response.json()
    except ValueError:
        return False, redact(f"Not JSON: {response.text[:500]}")


def discover(client):
    ok, services = request(client, "GET", "/services")
    print("GET /services:", "OK" if ok else services)
    if not ok:
        return 1
    report = {"services": services, "jobs": {}}
    for job, (query, providers) in JOBS.items():
        for provider in providers:
            ok, found = request(client, "POST", "/search",
                                json={"query": query, "provider": provider})
            entry = {"ok": ok, "result": found, "schemas": {}}
            report["jobs"][f"{job} / {provider}"] = entry
            print(f"\n{job} / {provider}:", "OK" if ok else found)
            candidates = found.get("candidates", []) if ok and isinstance(found, dict) else []
            for route in candidates[:3]:  # top 3 only, to save credits
                route_id = route.get("routeId")
                if not route_id:
                    continue
                print(f"  {route_id}  {route.get('method')} {route.get('path')}")
                _, schema = request(client, "GET", f"/routes/{route_id}")
                entry["schemas"][route_id] = schema
    with open("discovery.json", "w", encoding="utf-8") as file:
        file.write(redact(json.dumps(report, indent=2)))
    print("\nSaved discovery.json")
    return 0


def call(client, body_file):
    with open(body_file, encoding="utf-8") as file:
        body = json.load(file)
    ok, data = request(client, "POST", "/call", json=body)
    print("OK" if ok else "FAILED")
    print(redact(json.dumps(data, indent=2))[:3000])
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if not (args == ["discover"] or (len(args) == 2 and args[0] == "call")):
        print(__doc__)
        return 2
    if not KEY:
        print("PRODUCK_API_KEY is empty. Add it to .env")
        return 1
    headers = {"Authorization": f"Bearer {KEY}"}
    with httpx.Client(base_url=BASE_URL, headers=headers, timeout=30) as client:
        return discover(client) if args == ["discover"] else call(client, args[1])


if __name__ == "__main__":
    sys.exit(main())
