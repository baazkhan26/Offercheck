"""Four-state evidence, missing information and authenticity confidence.

Authenticity counts only independent support. Wording, salary and a company's existence earn nothing.
"""
import re

import extract

VERIFIED, FAILED, UNKNOWN, UNAVAILABLE = "VERIFIED", "FAILED", "UNKNOWN", "UNAVAILABLE"
WARNING = ("Limited verification possible. The submitted message does not contain sufficient information to "
           "independently establish the sender's identity or verify the advertised vacancy.")
REFERENCE = re.compile(r"\b(?:job|requisition|req|reference|ref|application|vacancy)\b\.?\s*"
                       r"(?:id|no\.?|number|code)?\s*[:#-]\s*(?=[\w/-]*\d)[A-Z0-9][\w/-]{3,}", re.I)


def sender_state(result: dict) -> str:
    mail = {i["status"] for i in result["contact_verification"]["items"] if i["field"] == "email" and i.get("value")}
    overall = result["company_verification"]["status"]
    if overall == "mismatched" or "mismatched" in mail:
        return FAILED
    if mail == {"verified"}:
        return VERIFIED
    return UNAVAILABLE if mail and overall == "unavailable" else UNKNOWN


def states(result: dict) -> dict:
    job, people = result["job_verification"], result["contact_verification"]
    links = {u["verdict"] for u in result["url_analysis"]["urls"]}
    names = {i["status"] for i in people["items"] if i["field"] == "recruiter name"}
    pay = {r["result"] for r in job["comparison"] if r["field"] == "compensation"}
    company = result["company_verification"]["existence"]["status"]
    offered = job["extracted"].get("title")
    return {
        "Company exists": {"verified": VERIFIED, "unavailable": UNAVAILABLE}.get(company, UNKNOWN),
        "Sender domain": sender_state(result),
        "Recruiter": FAILED if people["status"] == "mismatched" else VERIFIED if "verified" in names
        else UNAVAILABLE if "unavailable" in names else UNKNOWN,
        "Vacancy": {"strong_match": VERIFIED, "partial_match": FAILED, "closed": FAILED,
                    "unavailable": UNAVAILABLE if offered else UNKNOWN}.get(job["status"], UNKNOWN),
        "URL security": FAILED if links & {"malicious", "suspicious"} else
        VERIFIED if links == {"safe_indicator"} else UNKNOWN,
        "Compensation": VERIFIED if pay == {"match"} else FAILED if "differs" in pay else UNKNOWN,
    }


def available(text: str, result: dict) -> dict:
    """What the message itself supplies. Supplied is not the same as verified."""
    emails, links = extract.find_contacts(text)
    people = {i["field"] for i in result["contact_verification"]["items"] if i.get("value")}
    job = result["job_verification"]["extracted"]
    has = lambda pattern, values: any(re.search(pattern, v, re.I) for v in values)
    return {
        "Sender email address": bool(emails),
        "Recruiter name": "recruiter name" in people,
        "Recruiter designation": "designation" in people,
        "Company website": any(not re.sub(r"^https?://", "", u).strip("/").count("/") for u in links),
        "Job listing URL": has(r"job|career|vacanc|position|opening", links),
        "Job reference number": bool(REFERENCE.search(text)),
        "Application URL": has(r"apply|application|register|form", links),
        "Salary and employment conditions": bool(job.get("compensation") or job.get("employment_type"))
        or has(r"(₹|\brs\b|\binr\b|salary|stipend|\blpa\b)", [text]),
        "Interview and selection process": has(r"interview|assessment|\btest\b|\bround\b|select|shortlist", [text]),
        "Contact information": bool(emails) or "phone" in people,
    }


def assess(text: str, result: dict) -> dict:
    found, supplied = states(result), available(text, result)
    support = (("Sender domain", 35), ("Vacancy", 40), ("Recruiter", 10), ("URL security", 15))
    score = sum(points for name, points in support if found[name] == VERIFIED)
    if found["Sender domain"] != VERIFIED:
        score = min(score, 30)  # without the sender, a real vacancy or website can simply be copied
    if FAILED in found.values():
        score = min(score, 10)
    limited = not any(extract.find_contacts(text))
    return {"states": found, "authenticity_confidence": score, "available": supplied,
            "missing_information": [name for name, ok in supplied.items() if not ok],
            "limited_warning": WARNING if limited else None}
