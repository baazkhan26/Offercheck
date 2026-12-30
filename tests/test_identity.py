"""Company identity: reputable, fictional, unknown and lookalike cases, with fake services."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import extract
import main
import produck
from verification import domains

WIKI = "https://en.wikipedia.org/wiki/Acme"


def run(monkeypatch, company, text, site=None, wiki=None, page="", gleif=None, down=False):
    async def facts(http, message):
        return extract.Facts(company_name=company)

    async def summary(http, findings):
        return "ok"

    async def fake(http, route_id, body=None, query=None):
        if down:
            raise produck.ProduckError("HTTP 500")
        if route_id.startswith("exa"):
            if "includeDomains" in body:
                return {"results": [{"url": WIKI, "title": f"{company} - Wikipedia"}] if wiki else []}
            if "scam" in body["query"]:
                return {"results": []}
            return {"results": [{"url": site}] if site else []}
        if route_id.startswith("firecrawl"):
            text_ = f"| Website | [site]({wiki}) |" if body["url"] == WIKI else page
            return {"data": {"markdown": text_}}
        return {"data": [{"id": "1", "attributes": {"entity": {"legalName": {"name": gleif}}}}] if gleif else []}

    monkeypatch.setattr(extract, "extract_facts", facts)
    monkeypatch.setattr(extract, "summarise", summary)
    monkeypatch.setattr(produck, "call", fake)
    data = TestClient(main.app).post("/api/check", json={"text": text}).json()
    report = data["company_verification"]
    return data, report, {r["domain"]: r["status"] for r in report["sender_domains"]}


def message(*contacts):
    return "Thank you for applying. Your interview is next week. Contact " + " ".join(contacts)


@pytest.mark.parametrize("company,contact,domain", [
    ("Infosys", "hr@infosys.com", "infosys.com"),
    ("Tata Consultancy Services", "careers@tcs.com", "tcs.com"),
    ("Google", "hr@xwf.google.com", "xwf.google.com"),
    ("Amazon India", "https://joining.docs.amazon.com", "joining.docs.amazon.com"),
    ("Accenture", "https://accenture.wd103.myworkdayjobs.com/x", "accenture.wd103.myworkdayjobs.com"),
])
def test_reputable(monkeypatch, company, contact, domain):
    data, report, senders = run(monkeypatch, company, message(contact))
    assert senders == {domain: "verified"} and report["status"] == "verified"
    assert data["risk"] == "Low" and report["existence"]["status"] == "verified"
    proof = report["official_website"]["evidence"][0]
    assert proof["url"].startswith("https://") and datetime.fromisoformat(proof["checked_at"]).tzinfo


@pytest.mark.parametrize("company,contact", [
    ("Infosys", "hr@infosys-careers.com"),
    ("Infosys", "hr@infosyscareers.in"),
    ("Infosys", "hr@lnfosys.com"),
    ("Infosys", "hr@infosis.com"),
    ("Google", "hr@goog1e.com"),
    ("Google", "https://google.com.apply-now.xyz/form"),
    ("Google", "https://google.com.apply-now.top/form"),
    ("Amazon", "hr@arnazon.com"),
    ("Amazon", "https://amazon.hiring-portal.com/a"),
    ("Tata Consultancy Services", "hr@tcs-hiring.com"),
    ("Accenture", "recruiting@accenture-hr-help.com"),
])
def test_lookalikes(monkeypatch, company, contact):
    data, report, senders = run(monkeypatch, company, message(contact))
    assert report["status"] == "mismatched" and "mismatched" in senders.values()
    assert any(s["title"] == "Lookalike email or link domain" for s in data["signals"])
    assert data["score"] == 35 and data["assessment"]["verdict"] == "Suspicious"


def test_lookalike_without_ai_company_name(monkeypatch):
    data, report, _ = run(monkeypatch, None, message("hr@infosys-careers.com"))
    assert report["company"] == "infosys-careers" or report["company"] == "Infosys"
    assert report["status"] == "mismatched"


@pytest.mark.parametrize("host", ["infosys.com", "amazon.in", "metadata.com", "tcsion-learning.org", "amazingjobs.com"])
def test_ordinary_hosts_are_not_lookalikes(host):
    assert not domains.lookalikes([host], [("infosys", "infosys.com")], "Infosys", {"infosys.com"})


def test_free_email_and_other_domain_for_known_company(monkeypatch):
    _, report, senders = run(monkeypatch, "Infosys", message("infosys.hr@gmail.com", "hr@quickhire.net"))
    assert senders == {"gmail.com": "mismatched", "quickhire.net": "mismatched"}


def test_platform_and_subsidiary_are_unknown(monkeypatch):
    data, report, senders = run(monkeypatch, "Infosys", message("https://jobs.lever.co/x", "hr@infosysbpm.com"))
    assert set(senders.values()) == {"unknown"} and report["status"] == "unknown" and data["score"] == 0


def test_name_match_alone_is_not_verified(monkeypatch):
    _, report, senders = run(monkeypatch, "Acme", message("hr@acme.xyz"), site="https://acme.xyz")
    assert report["official_website"]["status"] == "unknown" and senders == {"acme.xyz": "unknown"}
    assert report["existence"]["status"] == "unknown"


def test_wikipedia_website_overrides_name_match(monkeypatch):
    data, report, senders = run(monkeypatch, "Acme", message("hr@acme.xyz"),
                                site="https://acme.xyz", wiki="https://acmegroup.com")
    assert report["official_website"]["url"] == "https://acmegroup.com"
    assert senders == {"acme.xyz": "mismatched"} and data["score"] == 20


def test_careers_and_published_emails(monkeypatch):
    page = "[Careers](https://acme.com/careers) write to jobs@acme.com or pr@agency.net"
    _, report, senders = run(monkeypatch, "Acme", message("hr@acme.com", "hr@agency.net"),
                             site="https://acme.com", wiki="https://acme.com", page=page)
    assert report["careers_portal"] == {**report["careers_portal"], "status": "verified", "url": "https://acme.com/careers"}
    assert {d["domain"]: d["status"] for d in report["email_domains"]} == {"acme.com": "verified", "agency.net": "unknown"}
    assert senders == {"acme.com": "verified", "agency.net": "unknown"}


def test_fictional_company(monkeypatch):
    data, report, senders = run(monkeypatch, "Zentrovia Softworks", message("hr@zentrovia-soft.com"))
    assert report["existence"]["status"] == "unknown" and report["official_website"]["status"] == "unknown"
    assert senders == {"zentrovia-soft.com": "unknown"} and data["score"] == 0


def test_registered_name_is_not_proof(monkeypatch):
    _, report, _ = run(monkeypatch, "Acme", message("hr@gmail.com"), gleif="Acme Foods Limited")
    assert report["existence"]["status"] == "unknown" and report["status"] == "unknown"


def test_services_down(monkeypatch):
    _, report, senders = run(monkeypatch, "Acme", message("hr@acme.com"), down=True)
    assert report["status"] == "unavailable" and senders == {"acme.com": "unavailable"}
    assert report["existence"]["status"] == "unavailable"


def test_services_down_known_company_still_compares(monkeypatch):
    _, report, senders = run(monkeypatch, "Infosys", message("hr@infosys-careers.com"), down=True)
    assert senders == {"infosys-careers.com": "mismatched"}
