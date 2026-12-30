"""Phase 2 with the real services: listed, unlisted, fictional and lookalike cases. Uses credits."""
import json

from fastapi.testclient import TestClient

from main import app

SAMPLES = {
    "listed": "Hello, your Infosys interview is next week. Please reply to hr@infosys.com to confirm.",
    "unlisted": "Hello, your Zoho interview is next week. Please reply to careers@zohocorp.com to confirm.",
    "fictional": "Hello, your Zentrovia Softworks interview is next week. Reply to hr@zentrovia-soft.com.",
    "lookalike": "Hello, your Infosys interview is next week. Please reply to hr@infosys-careers.com.",
}
client = TestClient(app)
for name, text in SAMPLES.items():
    report = client.post("/api/check", json={"text": text}).json()["company_verification"]
    print(name, json.dumps(report, indent=2))
