"""OfferCheck API. The checks themselves are in verification/."""
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

import extract
import scoring
from verification import base, company, domains, identity, links, log, recruiter, risk, text_analysis

load_dotenv(Path(__file__).with_name(".env"))
app = FastAPI(title="OfferCheck")


class Offer(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=30, max_length=5000)


async def analyse(client, text):
    message = await base.run_async("text_analysis", "Message analysis", text_analysis.analyse, client, text)
    emails = message.data.get("emails", [])
    sender = base.run("recruiter", "Recruiter check", recruiter.verify, emails)
    links_found = message.data.get("links", [])
    hosts = domains.hosts_in(text, emails + links_found)
    claimed = message.data.get("company", "")
    if not message.data.get("company_from_ai") and not domains.find_company(claimed):
        # the name was only guessed from an address: see whether that address imitates a known company
        claimed = next((e["company"] for e in domains.REGISTRY for h in hosts
                        if domains.resembles(h, e["brand"], scoring.domain_of(e["website"]), False)), claimed)
    employer = await base.run_async("company", "Company checks", company.verify, client, claimed)
    reference = employer.data.get("reference") or identity.no_reference()
    known = domains.find_company(claimed)
    if known and not reference["primary"]:
        reference["brand"], reference["primary"] = known["brand"], scoring.domain_of(known["website"])
    references = [(reference["brand"], reference["primary"])] if reference["primary"] else []
    accepted = reference["domains"] | reference["related"]
    try:
        lookalikes = domains.lookalikes(hosts, references, reference["company"], accepted)
    except Exception as error:
        log.failure("lookalike detection", error)
        lookalikes = {}

    signals = {**message.signals, **sender.signals, **employer.signals}
    checks = message.checks + sender.checks + employer.checks
    risk.drop_unsupported_report(signals, checks)

    compared = base.run("links", "Email and link domains", links.verify, emails, links_found,
                        reference, lookalikes, bool(signals))
    signals.update(compared.signals)
    checks += compared.checks

    result = risk.assess(signals, checks, message)
    try:
        result["summary"] = await extract.summarise(client, result)
    except Exception as error:
        log.failure("AI summary", error)
        result["summary"] = f"Risk level: {result['risk']}. Warning signs found: {len(signals)}. See the details below."

    # added after the summary, so the summary prompt stays the same as before
    report = employer.data.get("report") or identity.empty(claimed)
    try:
        report["sender_domains"] = identity.sender_domains(emails, links_found, reference, lookalikes)
        report["status"] = identity.overall(report["sender_domains"], reference)
    except Exception as error:
        log.failure("company report", error)
        report["status"] = identity.UNAVAILABLE
    result["company_verification"] = report
    return result


@app.post("/api/check")
async def api_check(offer: Offer):
    async with httpx.AsyncClient(timeout=30) as client:
        return await analyse(client, offer.text)


static = Path(__file__).with_name("static")
if static.is_dir():  # added in phase 3
    app.mount("/", StaticFiles(directory=static, html=True))
