# P12: GHL Lead Response Agent

Lead qualification engine that classifies inbound GoHighLevel leads as **hot / warm / cold** using Gemini 2.5 Flash, then sends a personalized first-touch message via the GHL API (email or SMS based on which channel the lead provided).

Built for marketing agencies running GHL pipelines that need automated triage and personalized outreach the moment a form submission lands.

## Stack

- Gemini 2.5 Flash via `google-genai` SDK
- GoHighLevel API (Private Integration Token)
- Python 3.10+

## Quick start

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

# Copy .env.example to .env and fill in your keys
cp .env.example .env

# Qualify a lead (reads lead JSON, returns hot/warm/cold + a message)
python qualify_lead.py

# Send the qualification result back into GHL as a contact note + outreach
python send_response.py
```

## Environment

See [.env.example](.env.example):
- `GEMINI_API_KEY` — from [aistudio.google.com](https://aistudio.google.com)
- `GHL_API_TOKEN` — Private Integration Token from your GHL agency settings
- `GHL_LOCATION_ID` — sub-account location ID

## How it works

1. `qualify_lead.py` — pulls lead data (name, email, phone, source, tags, form fields), asks Gemini to score it and draft a tailored first message that references something specific about the lead.
2. `send_response.py` — pushes the AI message into GHL: SMS if phone present, email otherwise. Also adds a qualification tag (`hot-lead` / `warm-lead` / `cold-lead`) to the contact.
