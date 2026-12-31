"""Run the visible checks in order and yield each result as soon as it returns."""
import asyncio
import json
import re

import extract
import rules
import scoring

from . import company, contacts, domains, log

PASS, FAIL, UNCLEAR = "pass", "fail", "unclear"
SCAM_WORDS = re.compile(r"\b(scam|fraud|fake|phishing|complaint)\w*", re.I)
FLAGS = {"money": "Asks you to pay money", "credentials": "Asks for an OTP, password or PIN",
         "no_interview": "Selected without an interview", "task_scam": "Promises pay for simple tasks",
         "free_email": "Uses a free email address", "chat_app": "Moves you to a chat app",
         "short_link": "Uses a shortened link"}
STEPS = [("domain", "Company domain verification", "Company list, then Produck lookup"),
         ("email", "Recruiter email type", "Local check"),
         ("phone", "Phone number lookup", "Produck: exa:post:/search"),
         ("text", "Red flags in the text", "Local rules"),
         ("full", "Full verification: company, vacancy, links, AI", "Produck and Gemini")]


async def reports(client, value: str) -> str | None:
    """A public page that names the value next to scam wording."""
    for r in await company.search(client, f'"{value}" scam fraud complaint', numResults=5):
        highlights = r.get("highlights") if isinstance(r.get("highlights"), list) else []
        page = " ".join([company._text(r.get("title")), *map(company._text, highlights)])
        if value.lower() in page.lower() and SCAM_WORDS.search(page):
            return r["url"]
    return None


def known(email: str) -> bool:
    return any(scoring.domain_of(email) == scoring.domain_of(e["website"]) for e in domains.REGISTRY)


async def domain_step(client, text):
    """Is each domain the company's own? Ownership only, no reputation search."""
    emails, links = extract.find_contacts(text)
    hosts = dict.fromkeys(domains.host_of(x) for x in emails + links)
    own = [h for h in hosts if h and scoring.domain_of(f"https://{h}") not in scoring.FREE]
    if not own:
        return UNCLEAR, "No company domain in the message.", None
    for host, why in domains.lookalikes(own, [], "", set()).items():
        return FAIL, f"{host}: lookalike domain, it {why}.", None
    unknown = [h for h in own if not known(f"x@{h}")]
    if not unknown:
        return PASS, f"{own[0]} is a confirmed company domain on our list.", None
    name = (await extract.extract_facts(client, text)).company_name
    if not name:
        return UNCLEAR, "No company name found to check the domain against.", None
    official = (await company.website(client, name))[0]
    if official["status"] != "verified" or not official.get("url"):
        return UNCLEAR, f"Could not confirm the official website of {name}.", None
    expected = scoring.domain_of(official["url"])
    if all(scoring.domain_of(f"https://{h}") == expected for h in unknown):
        return PASS, f"Matches the official website of {name} ({expected}).", official["url"]
    return FAIL, f"{unknown[0]} is not {name}'s official domain ({expected}). Agencies may use their own.", official["url"]


async def email_step(client, text):
    emails = extract.find_contacts(text)[0]
    if not emails:
        return UNCLEAR, "No email address in the message.", None
    free = [e for e in emails if scoring.domain_of(e) in scoring.FREE]
    if free:
        return FAIL, f"Free email ({scoring.domain_of(free[0])}) used for recruiting. A warning sign, not proof.", None
    if all(map(known, emails)):
        return PASS, "Company email domain on our list. Sender addresses can still be forged.", None
    return UNCLEAR, "Not a free provider, but not a domain we can confirm.", None


async def phone_step(client, text):
    phones = contacts.PHONE.findall(text)
    if not phones:
        return UNCLEAR, "No phone number in the message.", None
    url = await reports(client, phones[0])
    if url:
        return FAIL, "A public page lists this number with scam wording.", url
    return UNCLEAR, "No public scam report found. The owner of the number is not verified.", None


async def text_step(client, text):
    found = [FLAGS[k] for k in rules.scan(text) if k in FLAGS]
    if found:
        return FAIL, ". ".join(found) + ".", None
    return PASS, "No fee, urgent payment or credential request found by the rules.", None


def verdict(rows: dict, assessment: dict | None) -> dict:
    flags = assessment["red_flags"] if assessment else []
    score = assessment["score"] if assessment else 0
    failed = [rows[k] for k in ("text", "email", "phone", "domain") if rows.get(k, ("",))[0] == FAIL]
    if score >= 50 or rows.get("text", ("",))[0] == FAIL and score >= 25:
        label = "Likely scam"
    elif failed or score >= 25:
        label = "Suspicious"
    elif rows.get("email", ("",))[0] == PASS and assessment and not flags:
        label = "Looks legit"
    else:
        label = "Can’t confirm"
    reasons = [r[1] for r in failed] + [f["title"] for f in flags]
    return {"label": label, "reasons": list(dict.fromkeys(reasons))[:3]}


def line(**event) -> str:
    return json.dumps(event) + "\n"


async def run(client, text: str, analyse):
    yield line(type="steps", steps=[{"id": i, "title": t, "via": v} for i, t, v in STEPS])
    rows, full = {}, None
    functions = {"domain": domain_step, "email": email_step, "phone": phone_step, "text": text_step}
    for step, _, _ in STEPS:
        yield line(type="row", id=step, state="running", reason="Checking…")
        url = None
        try:
            if step == "full":
                full = await asyncio.wait_for(analyse(client, text), 200)
                a = full["assessment"]
                state = FAIL if a["score"] >= 25 else UNCLEAR
                reason = f"Risk score {a['score']} of 100. Red flags: {len(a['red_flags'])}."
                skipped = sum(c["status"] == "could_not_check" for c in full["checks"])
                if skipped:
                    reason += f" Checks that could not run: {skipped}."
                elif state == UNCLEAR and not a["red_flags"]:
                    state = PASS
            else:
                state, reason, url = await asyncio.wait_for(functions[step](client, text), 20)
        except Exception as error:
            log.failure(f"timeline {step}", error)
            state, reason = UNCLEAR, f"Check failed: {type(error).__name__}: {str(error)[:120] or 'timed out'}"
        rows[step] = (state, reason)
        yield line(type="row", id=step, state=state, reason=reason, url=url)
    yield line(type="done", **verdict(rows, full and full["assessment"]), result=full)
