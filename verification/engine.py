"""One evidence-based assessment from all modules. Each kind of concern is counted once."""
import scoring

from .evidence import sender_state
from .identity import now

AI_FAMILY = {"payment": "payment", "early_sensitive_data": "sensitive_data", "no_evaluation": "selection",
             "process_contradiction": "selection", "unrealistic_pay": "pay", "unusual_promise": "pay",
             "manipulative_urgency": "urgency", "vague_terms": "description",
             "inconsistent_description": "description", "unclear_process": "description",
             "unsupported_selection": "selection", "unusual_onboarding": "onboarding"}
SIGNAL_FAMILY = {"money": "payment", "credentials": "sensitive_data", "no_interview": "selection",
                 "task_scam": "pay", "free_email": "sender", "domain": "sender", "short_link": "link",
                 "chat_app": "chat", "scam_report": "report"}
AI_ONLY_CAP = 45  # AI reading alone never reaches High


def level(score: int) -> str:
    return "Critical" if score >= 75 else "High" if score >= 50 else "Moderate" if score >= 25 else "Low"


def assess(result: dict, fired: dict, analysed: bool) -> dict:
    company, job = result["company_verification"], result["job_verification"]
    people, ai, links = result["contact_verification"], result["pattern_analysis"], result["url_analysis"]["urls"]
    found: dict[str, list] = {}  # family -> [(points, independent, title, detail, url)]

    def add(family, points, title, detail, url=None, independent=True):
        found.setdefault(family, []).append((points, independent, title, detail, url))

    for key, s in fired.items():
        add(SIGNAL_FAMILY.get(key, key), scoring.POINTS[key], s["title"], s["detail"], s["source_url"])
    for row in company["sender_domains"]:
        if row["status"] == "mismatched" and row["reason"].startswith("Lookalike"):
            add("sender", 35, "Lookalike domain", f"{row['domain']}: {row['reason']}")
    for row in people["items"]:
        if row["status"] == "mismatched":
            add("sender", 20, "Contact does not match the company", row["detail"], row["evidence_url"])
    for u in links:
        if u["verdict"] == "malicious":
            add("threat", 80, "Link listed as malicious", u["url"])
        elif u["verdict"] == "suspicious":
            # lookalikes and domain differences are already counted as sender identity
            other = [x for x in u["findings"] if not x.startswith(("Lookalike", "Not on the company"))]
            if other:
                add("link", 25 if any("IP address" in x or "downloadable" in x for x in other) else 15, "Suspicious link", " ".join(other))
    if job["status"] in ("closed", "partial_match"):
        add("vacancy", 15, "Offer conflicts with the official vacancy", job["detail"], job["vacancy_url"])
    for i in ai["indicators"]:
        if i["category"] not in AI_FAMILY:  # context only: never adds risk
            continue
        points = {"high": 25, "medium": 15, "low": 5}[i["severity"]] * {"high": 1, "medium": .7, "low": .4}[i["confidence"]]
        add(AI_FAMILY[i["category"]], round(points), i["title"],
            f"{i['explanation']} Message says: “{i['quote']}”", independent=False)

    flags, firm, soft = [], 0, 0
    for entries in found.values():
        points, _, title, detail, url = max(entries, key=lambda e: (e[0], e[1]))
        independent = any(e[1] for e in entries)
        firm, soft = firm + (points if independent else 0), soft + (0 if independent else points)
        flags.append({"title": title, "detail": detail, "source_url": url, "points": points,
                      "basis": "rule or lookup" if independent else "AI reading only"})
    flags.sort(key=lambda f: -f["points"])
    score = min(100, firm + min(soft, AI_ONLY_CAP))
    if not firm:
        score = min(score, AI_ONLY_CAP)

    sender = {"VERIFIED": "verified", "FAILED": "mismatched"}.get(sender_state(result), "unknown")
    recruiter_named = any(i["field"] == "recruiter name" and i["status"] == "verified" for i in people["items"])
    positives = [text for ok, text in (
        (company["existence"]["status"] == "verified", "The company is documented. This alone does not make the offer genuine."),
        (company["official_website"]["status"] == "verified", "The official website is confirmed."),
        (sender == "verified", "Sender domain matches the company. Addresses can still be forged."),
        (job["status"] == "strong_match", "A matching vacancy is on the official careers portal."),
        (recruiter_named, "The recruiter’s name appears on the company website.")) if ok]
    verdict = ("Suspicious" if score >= 25 else
               "Verified" if not flags and sender == "verified" and job["status"] == "strong_match" else "Unverified")
    confidence = sum(points for ok, points in (
        (analysed, 20), (ai["status"] == "completed", 15), (company["official_website"]["status"] == "verified", 20),
        (sender in ("verified", "mismatched"), 20), (job["status"] in ("strong_match", "partial_match", "closed"), 15),
        (any(c["name"] == "Scam reports" and c["status"] != "could_not_check" for c in result["checks"]), 10)) if ok)

    missing = [f"{i['field']}: not in the message" for i in people["items"] if i["status"] == "missing"]
    missing += [f"job {k.replace('_', ' ')}: not identified" for k, v in job["extracted"].items() if not v and k != "company"]
    missing += [f"Not checked: {c['name']}. {c['detail']}" for c in result["checks"] if c["status"] == "could_not_check"]

    offered = job["extracted"]["compensation"]
    row = next((r for r in job["comparison"] if r["field"] == "compensation"), None)
    concern = next((i for i in ai["indicators"] if i["category"] == "unrealistic_pay"), None)
    pay = ("No pay is stated." if not offered else
           f"Offered: {offered}. " + (concern["explanation"] if concern else
           "Differs from the official vacancy." if row and row["result"] == "differs" else
           "Matches the official vacancy." if row and row["result"] == "match" else
           "Could not be compared with an official figure."))

    evidence = []
    for name in ("existence", "official_website", "careers_portal"):
        evidence += [{"url": e["url"], "source": e["source"], "checked_at": e["checked_at"]} for e in company[name]["evidence"]]
    evidence += [{"url": f["source_url"], "source": f["title"], "checked_at": now()} for f in flags if f["source_url"]]
    evidence += [{"url": i["evidence_url"], "source": i["field"], "checked_at": people["checked_at"]}
                 for i in people["items"] if i["evidence_url"]]
    if job["vacancy_url"]:
        evidence.append({"url": job["vacancy_url"], "source": "official vacancy page", "checked_at": job["checked_at"]})
    unique = list({e["url"]: e for e in evidence}.values())

    modules = {"Company": company["existence"]["status"], "Vacancy": job["status"], "Recruiter": people["status"],
               "Sender domain": sender,
               "URL security": next((v for v in ("malicious", "suspicious", "unknown", "safe_indicator")
                                     if any(u["verdict"] == v for u in links)), "no links")}
    observations = [f"{i['title']}: {i['explanation']}" for i in ai["indicators"] if i["category"] not in AI_FAMILY]
    return {"observations": observations, "verdict": verdict, "risk": level(score), "score": score, "confidence_score": confidence,
            "modules": modules, "compensation": pay, "red_flags": flags, "positives": positives,
            "missing": missing, "evidence": unique, "assessed_at": now()}
