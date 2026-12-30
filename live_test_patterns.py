"""Real Gemini judgement on polished scams and genuine messages. Needs .env."""
import asyncio
from pathlib import Path

import httpx
from dotenv import load_dotenv

from verification import patterns

SAMPLES = [
    ("scam", "Following a review of your profile, we are pleased to appoint you as Data Associate at Rs 95,000 per month for two hours of daily work. No interview is required. To reserve your workstation, a refundable security amount of Rs 6,500 is payable before Friday."),
    ("scam", "Dear Candidate, your selection for the Operations Analyst position is confirmed. Before your first discussion with our team, please share your PAN, Aadhaar and bank account details so that payroll can be activated today."),
    ("scam", "We are delighted to offer you the Senior Manager role. Freshers are welcome and duties will be explained later. Onboarding requires purchasing our certified course from our partner within 24 hours."),
    ("genuine", "Thank you for interviewing with us last week. We would like to offer you the internship at Rs 25,000 per month. Please review the attached letter and reply by 15 January."),
    ("genuine", "hi, u cleared round 1. tech interview is monday 11am on video call, keep ur college id ready. no fees at any stage."),
    ("genuine", "Your offer is signed. For background verification, please upload your ID and degree certificate on the employee portal before your joining date."),
]


async def main():
    load_dotenv(Path(__file__).with_name(".env"))
    async with httpx.AsyncClient(timeout=30) as client:
        for kind, text in SAMPLES:
            report = await patterns.analyse(client, text, {})
            print(kind, report["status"], [(i["category"], i["severity"], i["confidence"]) for i in report["indicators"]])


asyncio.run(main())
