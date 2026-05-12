#!/usr/bin/env python3
"""
Day 18 — run PDF summary workflow over HTTP (scheduler / cron friendly).

Windows: Task Scheduler → Action → Program: path\to\venv\python.exe
         Arguments: scripts\run_scheduled_workflow.py
         Start in: project folder (ai-chatbot)

Environment (optional):
  WORKFLOW_API_URL       default http://127.0.0.1:8000/workflow/summary
  WORKFLOW_FOCUS         optional topic string
  WORKFLOW_BODY_JSON     if set, replaces entire JSON body (advanced)

  WORKFLOW_NOTIFY              true/false → generic webhook
  WORKFLOW_WEBHOOK_URL         optional override URL for this run
  WORKFLOW_NOTIFY_SLACK        true/false
  WORKFLOW_SLACK_WEBHOOK_URL   optional
  WORKFLOW_NOTIFY_EMAIL        true/false  (needs SMTP on server .env)
  WORKFLOW_NOTIFY_SHEET        true/false
  WORKFLOW_SHEET_WEBHOOK_URL   optional

Requires the FastAPI server running and at least one PDF indexed (same as UI).
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request


def _bool_env(key: str) -> bool:
    return os.environ.get(key, "").strip().lower() in ("1", "true", "yes", "on")


def _str_env(key: str) -> str | None:
    v = os.environ.get(key, "").strip()
    return v or None


def main() -> int:
    url = _str_env("WORKFLOW_API_URL") or "http://127.0.0.1:8000/workflow/summary"

    raw_override = os.environ.get("WORKFLOW_BODY_JSON")
    if raw_override and raw_override.strip():
        try:
            body = json.loads(raw_override)
        except json.JSONDecodeError as e:
            print("WORKFLOW_BODY_JSON is not valid JSON:", e, file=sys.stderr)
            return 1
    else:
        body = {
            "focus": _str_env("WORKFLOW_FOCUS"),
            "notify": _bool_env("WORKFLOW_NOTIFY"),
            "webhook_url": _str_env("WORKFLOW_WEBHOOK_URL"),
            "notify_slack": _bool_env("WORKFLOW_NOTIFY_SLACK"),
            "slack_webhook_url": _str_env("WORKFLOW_SLACK_WEBHOOK_URL"),
            "notify_email": _bool_env("WORKFLOW_NOTIFY_EMAIL"),
            "notify_sheet": _bool_env("WORKFLOW_NOTIFY_SHEET"),
            "sheet_webhook_url": _str_env("WORKFLOW_SHEET_WEBHOOK_URL"),
        }

    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            print(raw)
            return 0 if getattr(resp, "status", 200) < 400 else 1
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        print("HTTP", e.code, err_body, file=sys.stderr)
        return 1
    except urllib.error.URLError as e:
        print("Request failed:", e.reason, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
