"""
P12: GHL Response Sender
Sends AI-generated response via GHL email/SMS, tags contact, creates opportunity.
Called by n8n after qualify_lead.py returns.
"""

import os
import json
import sys
import httpx
from datetime import datetime, timedelta
from dotenv import load_dotenv
from qualify_lead import qualify_lead, qualify_for_reengagement

load_dotenv()

GHL_TOKEN = os.getenv("GHL_API_KEY")
GHL_LOCATION = os.getenv("GHL_LOCATION_ID")
GHL_BASE = "https://services.leadconnectorhq.com"
GHL_HEADERS = {
    "Authorization": f"Bearer {GHL_TOKEN}",
    "Version": "2021-07-28",
    "Content-Type": "application/json",
}

DEFAULT_PIPELINE_ID = os.getenv("GHL_DEFAULT_PIPELINE_ID", "")
DEFAULT_STAGE_ID = os.getenv("GHL_DEFAULT_STAGE_ID", "")


def send_message(contact_id: str, message: str, channel: str = "email", subject: str = "") -> dict:
    with httpx.Client(headers=GHL_HEADERS, timeout=30) as client:
        payload = {
            "type": "Email" if channel == "email" else "SMS",
            "contactId": contact_id,
            "message": message,
        }
        if channel == "email" and subject:
            payload["subject"] = subject
        resp = client.post(f"{GHL_BASE}/conversations/messages", json=payload)
        resp.raise_for_status()
        return resp.json()


def tag_contact(contact_id: str, tags: list[str]) -> dict:
    with httpx.Client(headers=GHL_HEADERS, timeout=30) as client:
        resp = client.put(f"{GHL_BASE}/contacts/{contact_id}", json={"tags": tags})
        resp.raise_for_status()
        return resp.json()


def create_opportunity(contact_id: str, name: str) -> dict:
    if not DEFAULT_PIPELINE_ID or not DEFAULT_STAGE_ID:
        print("  ⚠️ No pipeline/stage configured — skipping")
        return {}
    with httpx.Client(headers=GHL_HEADERS, timeout=30) as client:
        payload = {
            "pipelineId": DEFAULT_PIPELINE_ID,
            "pipelineStageId": DEFAULT_STAGE_ID,
            "locationId": GHL_LOCATION,
            "contactId": contact_id,
            "name": name,
            "status": "open",
        }
        resp = client.post(f"{GHL_BASE}/opportunities/", json=payload)
        resp.raise_for_status()
        return resp.json()


def handle_new_lead(webhook_payload: dict) -> dict:
    """Main entry point for n8n webhook."""
    contact_id = webhook_payload.get("id", "")
    lead_data = {
        "firstName": webhook_payload.get("firstName", ""),
        "lastName": webhook_payload.get("lastName", ""),
        "email": webhook_payload.get("email", ""),
        "phone": webhook_payload.get("phone", ""),
        "source": webhook_payload.get("source", ""),
        "tags": webhook_payload.get("tags", []),
        "customFields": webhook_payload.get("customFields", {}),
    }

    print(f"📥 New lead: {lead_data['firstName']} {lead_data['lastName']} ({lead_data['source']})")

    # 1. AI qualifies + drafts response
    print("  🤖 Qualifying...")
    qualification = qualify_lead(lead_data)
    if "error" in qualification:
        print(f"  ❌ AI error: {qualification['error']}")
        return qualification

    print(f"  ✅ {qualification['qualification']} | {qualification['channel']}")

    # 2. Send via GHL
    try:
        send_message(contact_id, qualification["message"], qualification["channel"], qualification.get("subject", ""))
        print("  ✅ Message sent")
    except Exception as e:
        print(f"  ❌ Send failed: {e}")

    # 3. Tag
    try:
        existing = lead_data.get("tags", [])
        tag_contact(contact_id, existing + [qualification["tag"]])
    except Exception as e:
        print(f"  ⚠️ Tag failed: {e}")

    # 4. Create opportunity
    lead_name = f"{lead_data['firstName']} {lead_data['lastName']}".strip() or "Unknown"
    try:
        create_opportunity(contact_id, lead_name)
    except Exception as e:
        print(f"  ⚠️ Opp failed: {e}")

    return {"contact_id": contact_id, "qualification": qualification["qualification"], "sent": True}


def run_stale_reengagement(days: int = 3) -> list[dict]:
    """Daily cron: find stale leads, re-engage."""
    print(f"🔄 Finding leads stale {days}+ days...")
    cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat() + "Z"
    results = []

    with httpx.Client(headers=GHL_HEADERS, timeout=30) as http:
        resp = http.get(f"{GHL_BASE}/opportunities/search", params={
            "location_id": GHL_LOCATION, "status": "open", "limit": 100,
        })
        resp.raise_for_status()
        opps = resp.json().get("opportunities", [])

    stale = [o for o in opps if (o.get("lastStatusChangeAt") or o.get("updatedAt", "")) < cutoff]
    print(f"  Found {len(stale)} stale leads")

    for opp in stale[:10]:
        contact_id = opp.get("contactId", "")
        if not contact_id:
            continue

        with httpx.Client(headers=GHL_HEADERS, timeout=30) as http:
            resp = http.get(f"{GHL_BASE}/contacts/{contact_id}")
            if resp.status_code != 200:
                continue
            contact = resp.json().get("contact", {})

        days_stale = days
        try:
            updated = opp.get("updatedAt", "")[:19]
            days_stale = (datetime.utcnow() - datetime.fromisoformat(updated)).days
        except Exception:
            pass

        print(f"  ✍️ Re-engaging: {contact.get('firstName', '?')} ({days_stale}d stale)")
        msg = qualify_for_reengagement(contact, days_stale)
        if "error" in msg:
            continue

        try:
            send_message(contact_id, msg["message"], msg.get("channel", "email"), msg.get("subject", ""))
            existing = contact.get("tags", [])
            if "ai-reengaged" not in existing:
                tag_contact(contact_id, existing + ["ai-reengaged"])
            results.append({"contact_id": contact_id, "sent": True})
            print("  ✅ Sent")
        except Exception as e:
            print(f"  ❌ {e}")
            results.append({"contact_id": contact_id, "sent": False})

    return results


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "reengage":
        days = int(sys.argv[2]) if len(sys.argv) > 2 else 3
        run_stale_reengagement(days)
    else:
        print("⚠️ DRY RUN — testing qualification only\n")
        test = {
            "id": "test-id",
            "firstName": "Sarah", "lastName": "Chen",
            "email": "sarah@example.com", "phone": "+6281234567890",
            "source": "Facebook Ads", "tags": [],
            "customFields": {"interested_in": "Social media management", "business_type": "Restaurant"},
        }
        result = qualify_lead(test)
        print(json.dumps(result, indent=2))
