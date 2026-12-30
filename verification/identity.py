"""Builds the structured company verification report.

Statuses: verified, mismatched, unknown (not enough evidence), unavailable (a lookup failed).
"""
from datetime import datetime, timezone

import scoring

from . import domains

VERIFIED, MISMATCHED, UNKNOWN, UNAVAILABLE = "verified", "mismatched", "unknown", "unavailable"
NOTE = "A real company and a matching domain do not prove that this message came from that company."


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def evidence(url: str, source: str, **extra) -> dict:
    return {"url": url, "source": source, "checked_at": now(), **extra}


def item(status: str, detail: str, url: str | None = None, proof: list | None = None) -> dict:
    return {"status": status, "url": url, "detail": detail, "evidence": proof or []}


def empty(company: str = "") -> dict:
    nothing = "Not checked: no company name was identified."
    return {"company": company or None, "checked_at": now(), "status": UNKNOWN,
            "existence": item(UNKNOWN, nothing), "official_website": item(UNKNOWN, nothing),
            "careers_portal": item(UNKNOWN, nothing), "email_domains": [], "sender_domains": [], "note": NOTE}


def no_reference() -> dict:
    return {"domains": set(), "hosts": set(), "related": set(), "brand": "", "company": "",
            "primary": None, "verified": False, "unavailable": False}


def sender_domains(emails: list[str], links: list[str], reference: dict, lookalikes: dict[str, str]) -> list[dict]:
    """One verdict for every email or link host in the message."""
    rows, seen = [], set()
    contacts = [("email", c) for c in emails] + [("link", c) for c in links]
    contacts += [("link", h) for h in lookalikes]
    for kind, value in contacts:
        host = domains.host_of(value)
        domain = scoring.domain_of(value)
        if not host or host in seen or (kind == "link" and any(s.startswith(host + ".") for s in lookalikes)):
            continue
        seen.add(host)
        if host in lookalikes:
            status, reason = MISMATCHED, f"Lookalike: it {lookalikes[host]}."
        elif domain in scoring.MAILERS:
            continue
        elif domain in scoring.FREE:
            status = MISMATCHED if reference["verified"] else UNKNOWN
            reason = "A free email service, not a company domain."
        elif host in reference["hosts"] or (reference["verified"] and domain in reference["domains"]):
            status, reason = VERIFIED, "Matches a domain backed by the evidence listed. This does not authenticate the message."
        elif domain in reference["related"]:
            status, reason = UNKNOWN, "Possibly a subsidiary or partner. Confirm on the company website."
        elif domain in domains.PLATFORMS:
            status, reason = UNKNOWN, "A recruitment or job platform. Anyone can post there."
        elif reference["verified"]:
            status, reason = MISMATCHED, "Not one of the company domains found. Subsidiaries and agencies may use others."
        elif reference["unavailable"]:
            status, reason = UNAVAILABLE, "A lookup failed, so this domain could not be compared."
        else:
            status, reason = UNKNOWN, "No independently confirmed company domain to compare with."
        rows.append({"domain": host, "kind": kind, "status": status, "reason": reason})
    return rows


def overall(rows: list[dict], reference: dict) -> str:
    statuses = {r["status"] for r in rows}
    if MISMATCHED in statuses:
        return MISMATCHED
    if statuses == {VERIFIED}:
        return VERIFIED
    return UNAVAILABLE if reference["unavailable"] and not reference["verified"] else UNKNOWN
