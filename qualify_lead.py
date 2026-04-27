"""
P12: Lead Qualification Engine (Gemini 2.5 Flash)
Uses the new google-genai SDK (not the deprecated google-generativeai).
"""

import os
import json
from google import genai
from google.genai import types
from dotenv import load_dotenv

import utils.transport
import utils.session
load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL = "gemini-2.5-flash"


def qualify_lead(lead_data: dict) -> dict:
    name = f"{lead_data.get('firstName', '')} {lead_data.get('lastName', '')}".strip()
    email = lead_data.get("email", "")
    phone = lead_data.get("phone", "")
    source = lead_data.get("source", "unknown")
    tags = lead_data.get("tags", [])
    custom = lead_data.get("customFields", {})

    lead_summary = (
        f"Name: {name or 'Unknown'}\n"
        f"Email: {email or 'Not provided'}\n"
        f"Phone: {phone or 'Not provided'}\n"
        f"Source: {source}\n"
        f"Existing tags: {', '.join(tags) if tags else 'None'}\n"
        f"Form/custom data: {json.dumps(custom) if custom else 'None'}\n"
        f"Available channels: {'email' if email else ''} {'sms' if phone else ''}"
    )

    prompt = f"""You are a lead qualification AI for a marketing agency.
Read the lead info, classify as hot/warm/cold, write a personalized first-touch message.

Rules:
- Reference something SPECIFIC about the lead (source, form data, industry)
- Sound human, not robotic
- Email: under 120 words, clear next step (book a call, reply)
- SMS: under 160 chars
- If from ads, acknowledge what they clicked on
- tag format: "ai-qualified-hot", "ai-qualified-warm", or "ai-qualified-cold"
- Use email if available, sms only if phone-only

Respond ONLY with valid JSON, no other text. Schema:
{{
  "qualification": "hot" | "warm" | "cold",
  "reasoning": "one sentence why",
  "channel": "email" | "sms",
  "subject": "email subject line",
  "message": "the actual message to send",
  "tag": "ai-qualified-hot" | "ai-qualified-warm" | "ai-qualified-cold"
}}

Lead data:
{lead_summary}"""

    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )

    try:
        return json.loads(response.text)
    except (json.JSONDecodeError, AttributeError) as e:
        return {"error": f"Parse failed: {e}", "raw": getattr(response, "text", "")}


def qualify_for_reengagement(lead_data: dict, days_stale: int) -> dict:
    name = f"{lead_data.get('firstName', '')} {lead_data.get('lastName', '')}".strip()
    email = lead_data.get("email", "")
    source = lead_data.get("source", "unknown")
    custom = lead_data.get("customFields", {})

    prompt = f"""You are writing a RE-ENGAGEMENT message for a lead that went quiet.
NOT a first touch — they already heard from us.

Rules:
- Acknowledge time passed WITHOUT being pushy
- Offer something new (insight, resource, updated offer) — not just "checking in"
- Email under 80 words, SMS under 160 chars
- Clear CTA: reply, book call, or "not interested"
- tag: "ai-reengaged"

Respond ONLY with valid JSON:
{{
  "qualification": "warm",
  "reasoning": "one sentence",
  "channel": "email" | "sms",
  "subject": "email subject",
  "message": "the message",
  "tag": "ai-reengaged"
}}

Lead: {name or 'Unknown'} | Email: {email} | Source: {source}
Days stale: {days_stale}
Custom data: {json.dumps(custom) if custom else 'None'}"""

    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )

    try:
        return json.loads(response.text)
    except (json.JSONDecodeError, AttributeError) as e:
        return {"error": f"Parse failed: {e}", "raw": getattr(response, "text", "")}


if __name__ == "__main__":
    test_lead = {
        "firstName": "Sarah",
        "lastName": "Chen",
        "email": "sarah.chen@example.com",
        "phone": "+6281234567890",
        "source": "Facebook Ads",
        "tags": [],
        "customFields": {
            "interested_in": "Social media management package",
            "business_type": "Restaurant",
            "monthly_budget": "$500-1000",
        },
    }

    print("=" * 50)
    print("TEST: New Lead Qualification")
    print("=" * 50)
    result = qualify_lead(test_lead)
    print(json.dumps(result, indent=2))

    print("\n" + "=" * 50)
    print("TEST: Stale Lead Re-engagement")
    print("=" * 50)
    result2 = qualify_for_reengagement(test_lead, days_stale=5)
    print(json.dumps(result2, indent=2))
