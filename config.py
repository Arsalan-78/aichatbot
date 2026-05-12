from dotenv import load_dotenv
import os

load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")

# Optional default webhook for Day 18 automation (POST /workflow/summary with notify=true).
_raw_wh = os.getenv("AUTOMATION_WEBHOOK_URL", "").strip()
AUTOMATION_WEBHOOK_URL = _raw_wh if _raw_wh else None

# Slack Incoming Webhooks (POST JSON {"text":"..."}).
_slack = os.getenv("SLACK_INCOMING_WEBHOOK_URL", "").strip()
SLACK_INCOMING_WEBHOOK_URL = _slack if _slack else None

# Google Apps Script (or similar) Web App URL — POST JSON for append-row automations.
_sheet = os.getenv("SHEETS_WEB_APP_URL", "").strip() or os.getenv("GOOGLE_APPS_SCRIPT_URL", "").strip()
SHEETS_WEB_APP_URL = _sheet if _sheet else None

# SMTP (optional) — used when notify_email=true on /workflow/summary.
SMTP_HOST = os.getenv("SMTP_HOST", "").strip() or None
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "").strip() or None
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip() or None
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes")
EMAIL_FROM = os.getenv("EMAIL_FROM", "").strip() or None
EMAIL_TO = os.getenv("EMAIL_TO", "").strip() or None  # comma-separated