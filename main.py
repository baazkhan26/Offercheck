"""OfferCheck API. The checks themselves are in verification/."""
import asyncio
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi.responses import StreamingResponse
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

import extract
import scoring
from verification import base, company, contacts, domains, engine, evidence, identity, links, log, patterns, recruiter, risk, text_analysis, timeline, urls, vacancy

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
    analysis = await patterns.analyse(client, text, {
        "warning_signs": list(signals), "checks": [{"name": c["name"], "status": c["status"]} for c in checks]})
    result["pattern_analysis"] = analysis
    result["url_analysis"] = await urls.analyse(client, text, reference, lookalikes)
    # added after the summary, so the summary prompt stays the same as before
    report = employer.data.get("report") or identity.empty(claimed)
    try:
        report["sender_domains"] = identity.sender_domains(emails, links_found, reference, lookalikes)
        report["status"] = identity.overall(report["sender_domains"], reference)
    except Exception as error:
        log.failure("company report", error)
        report["status"] = identity.UNAVAILABLE
    result["company_verification"] = report

    offer = {**message.data["job"], "company": claimed or None} if message.data.get("job") else {
        "title": None, "company": claimed or None, "location": None, "department": None,
        "employment_type": None, "compensation": None}
    async def contact_check():
        try:
            people = await contacts.verify(client, text, message.data.get("recruiter", {}), emails, claimed,
                                           reference, report.get("sender_domains", []))
        except Exception as error:
            log.failure("contact check", error)
            people = {"status": contacts.UNAVAILABLE, "items": [], "inconsistencies": [],
                      "checked_at": identity.now(), "note": contacts.NOTE}
        return people

    # independent lookups, run together to save time
    job, people = await asyncio.gather(
        vacancy.verify(client, offer, report.get("careers_portal") or {}), contact_check())
    result["job_verification"] = job
    # added after scoring: a vacancy result never changes the risk level or the confidence
    status = {vacancy.STRONG: "passed", vacancy.PARTIAL: "failed", vacancy.CLOSED: "failed"}.get(job["status"], "could_not_check")
    result["checks"] = result["checks"] + [{"name": "Job vacancy", "status": status, "detail": job["detail"]}]
    result["contact_verification"] = people
    status = {contacts.VERIFIED: "passed", contacts.MISMATCHED: "failed"}.get(people["status"], "could_not_check")
    result["checks"] = result["checks"] + [{"name": "Recruiter and contacts", "status": status,
                                            "detail": f"Result: {people['status']}."}]
    assessment = engine.assess(result, signals, bool(message.data.get("analysed")))
    assessment.update(evidence.assess(text, result))
    result["assessment"] = assessment
    result.update({k: assessment[k] for k in ("risk", "score", "confidence_score")})
    try:
        result["summary"] = await extract.summarise(client, {k: assessment[k] for k in ("verdict", "risk", "score", "red_flags", "positives",
                                                                       "authenticity_confidence", "missing_information", "limited_warning")})
    except Exception as error:
        log.failure("AI summary", error)
        result["summary"] = f"{assessment['verdict']}. {assessment['risk']} risk. Red flags: {len(assessment['red_flags'])}. See the details below."
    return result


@app.post("/api/check")
async def api_check(offer: Offer):
    async with httpx.AsyncClient(timeout=30) as client:
        return await analyse(client, offer.text)


@app.post("/api/check/stream")
async def api_check_stream(offer: Offer):
    async def events():
        async with httpx.AsyncClient(timeout=30) as client:
            async for event in timeline.run(client, offer.text, analyse):
                yield event
    return StreamingResponse(events(), media_type="application/x-ndjson")


static = Path(__file__).with_name("static")
if static.is_dir():  # added in phase 3
    app.mount("/", StaticFiles(directory=static, html=True))
