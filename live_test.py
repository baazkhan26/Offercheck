"""Run two invented offers through the real services (uses credits and Gemini quota)."""
import json

from fastapi.testclient import TestClient

from main import app

SAMPLES = {
    "scam": "Congratulations! You are selected at Zentrovia Softworks without interview. Pay Rs 2,499 training fee today or lose the seat. Reply to zentrovia.hr@gmail.com",
    "ordinary": "Hello, thank you for applying to Marigold Byte Labs. We would like to schedule an interview for the intern role next week. Please reply with a time that suits you.",
}
client = TestClient(app)
for name, text in SAMPLES.items():
    print(name, json.dumps(client.post("/api/check", json={"text": text}).json(), indent=2))
