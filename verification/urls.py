"""URL inspection. This server never opens a submitted URL itself."""
import asyncio
import ipaddress
import os
import re
from urllib.parse import urlsplit

import extract
import produck
import scoring

from . import domains, log

MALICIOUS, SUSPICIOUS, SAFE, UNKNOWN = "malicious", "suspicious", "safe_indicator", "unknown"
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "rb.gy", "ow.ly", "shorturl.at",
              "rebrand.ly", "lnkd.in", "t.ly", "tiny.cc", "buff.ly"}
FILES = re.compile(r"\.(exe|apk|msi|scr|bat|cmd|js|vbs|jar|zip|rar|7z|iso|dmg|docm|xlsm)$", re.I)
SCHEMED = re.compile(r"(?:\b(?:https?|hxxps?|ftp|file)://|\b(?:javascript|data):(?=\S))[^\s<>\"']+", re.I)
NOTE = "HTTPS and a matching domain do not prove that a link or message is genuine."


def extract_urls(text: str) -> list[str]:
    found = SCHEMED.findall(text)
    rest = SCHEMED.sub(" ", text)
    found += extract.find_contacts(rest)[1]
    return list(dict.fromkeys(u.rstrip(".,;:!?)]") for u in found))[:10]


def parse(url: str):
    """(split URL, hostname, is a public web address). Nothing is resolved or contacted."""
    value = re.sub(r"^hxxp", "http", url, flags=re.I)
    if not re.match(r"[a-z][a-z0-9+.-]*:(?!\d)", value, re.I):
        value = "http://" + value
    try:
        parts = urlsplit(value)
        host, port = (parts.hostname or "").rstrip("."), parts.port
    except ValueError:
        return None, "", False
    try:
        ipaddress.ip_address(host)
        public = False
    except ValueError:
        public = bool(re.search(r"\.([a-z]{2,}|xn--[a-z0-9-]+)$", host)
                      and not host.endswith((".local", ".internal", ".localhost", ".lan", ".home", ".arpa")))
    public = public and parts.scheme in ("http", "https") and port in (None, 80, 443) and "\\" not in url
    return parts, host, public


async def threat_lookup(url: str) -> dict:
    return {"status": "unavailable", "detail": "No threat intelligence route is connected."}


async def registration_lookup(domain: str) -> dict:
    return {"status": "unavailable", "detail": "No domain registration route is connected."}


async def follow(client, url: str) -> str | None:
    """Final address as reported by Firecrawl, which loads the page in its own sandbox."""
    body = await produck.call(client, "firecrawl:post:/scrape", body={"url": url, "formats": ["markdown"]})
    final = ((body.get("data") or {}).get("metadata") or {}).get("url")
    return final if isinstance(final, str) else None


async def redirect(client, url: str, parts, public: bool) -> dict:
    if os.getenv("URL_FOLLOW_REDIRECTS") != "1":
        return {"status": "not_checked", "detail": "Redirect inspection is switched off.", "final_url": None}
    # private addresses, files and links carrying tokens are never passed on
    if not public or parts.query or parts.fragment or FILES.search(parts.path):
        return {"status": "not_checked", "detail": "Not safe to open: private, file or personalised link.", "final_url": None}
    try:
        final = await asyncio.wait_for(follow(client, url), 20)
    except Exception as error:
        log.failure("redirect check", error)
        final = None
    if not final:
        return {"status": "unavailable", "detail": "The destination could not be checked.", "final_url": None}
    return {"status": "checked", "detail": "Destination reported by Firecrawl.", "final_url": final}


async def inspect(client, url: str, reference: dict, lookalikes: dict) -> dict:
    parts, host, public = parse(url)
    flags = []
    if not parts or parts.scheme not in ("http", "https"):
        flags.append("Not an ordinary web address.")
    elif not public:
        flags.append("Points to an IP address, private name, unusual port or malformed address.")
    if parts:
        if parts.username is not None:
            flags.append("Text before “@” can disguise the real destination.")
        if "xn--" in host or not host.isascii():
            flags.append("Uses international characters that can imitate other letters.")
        if FILES.search(parts.path):
            flags.append("Points to a downloadable program, script or archive. Do not open it.")
        if host.count(".") >= 4:
            flags.append("Unusually many subdomains.")
        if url.lower().startswith(("http:", "hxxp:")):
            flags.append("Not encrypted (HTTP).")
    short = scoring.domain_of(f"https://{host}") in SHORTENERS if host else False
    if short:
        flags.append("Shortened link: the destination is hidden.")

    moved = await redirect(client, url, parts, public) if parts else {"status": "not_checked", "detail": "Unreadable.", "final_url": None}
    final_host, final_public = host, public
    if moved["final_url"]:
        _, final_host, final_public = parse(moved["final_url"])
        if not final_public:
            flags.append("Redirects to a private or unusual address.")
        elif scoring.domain_of(f"https://{final_host}") != scoring.domain_of(f"https://{host}") and not short:
            flags.append(f"Redirects to a different domain: {final_host}.")
    for h in dict.fromkeys((host, final_host)):
        if h in lookalikes:
            flags.append(f"Lookalike domain: it {lookalikes[h]}.")

    official = bool(reference["verified"] and final_public and final_host
                    and scoring.domain_of(f"https://{final_host}") in reference["domains"])
    if reference["verified"] and public and not official and not short:
        flags.append("Not on the company's confirmed domains. It may be a legitimate third-party service.")

    threat, registration = {"status": "unavailable"}, {"status": "unavailable", "detail": "Not looked up."}
    if public:
        try:
            threat, registration = await asyncio.wait_for(asyncio.gather(
                threat_lookup(url), registration_lookup(scoring.domain_of(f"https://{final_host}"))), 20)
        except Exception as error:
            log.failure("link security services", error)
    # "not on the official domain" alone is information, not suspicion
    bad = [f for f in flags if not f.startswith("Not on the company")]
    verdict = (MALICIOUS if threat["status"] == "malicious" else SUSPICIOUS if bad
               else SAFE if official else UNKNOWN)
    return {"url": url[:300], "host": host, "verdict": verdict, "findings": flags,
            "official_domain": official, "shortened": short, "redirect": moved,
            "threat_intelligence": threat, "registration": registration}


async def analyse(client, text: str, reference: dict, lookalikes: dict) -> dict:
    rows = []
    for url in extract_urls(text):
        try:
            rows.append(await inspect(client, url, reference, lookalikes))
        except Exception as error:
            log.failure("link inspection", error)
            rows.append({"url": url[:300], "verdict": UNKNOWN, "findings": ["This link could not be inspected."]})
    return {"urls": rows, "note": NOTE}
