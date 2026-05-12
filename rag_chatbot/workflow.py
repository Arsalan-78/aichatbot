"""
Day 18: automation workflows — compose RAG + LLM + outbound HTTP (webhooks).

Keeps orchestration separate from the agent UI so you can schedule or chain steps later.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from ai import get_ai_response

from .agent import build_summary_prompt, format_sources, search_pdf


def _usable_chunks(chunks: List[Dict]) -> List[Dict]:
    return [c for c in chunks if (c.get("text") or "").strip()]


def is_allowed_webhook_url(url: str) -> bool:
    """Only http(s) with a host — blocks file:, javascript:, etc."""
    try:
        p = urlparse(url.strip())
    except Exception:
        return False
    return p.scheme in ("http", "https") and bool(p.netloc)


def notify_webhook_json(url: str, payload: Dict[str, Any], timeout: float = 20.0) -> Dict[str, Any]:
    """
    POST JSON to a webhook. Returns a small dict safe to return from the API
    (never raises — callers always get structured success/failure).
    """
    if not is_allowed_webhook_url(url):
        return {"ok": False, "error": "invalid_webhook_url", "detail": "Use http:// or https:// with a host."}

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            preview = raw[:500] + ("…" if len(raw) > 500 else "")
            return {
                "ok": True,
                "status_code": getattr(resp, "status", 200),
                "body_preview": preview or "(empty)",
            }
    except urllib.error.HTTPError as e:
        chunk = e.read().decode("utf-8", errors="replace")[:300]
        return {
            "ok": False,
            "error": "http_error",
            "status_code": e.code,
            "detail": chunk or str(e.reason),
        }
    except urllib.error.URLError as e:
        return {"ok": False, "error": "url_error", "detail": str(e.reason)}
    except Exception as e:
        return {"ok": False, "error": "unexpected", "detail": str(e)}


def run_pdf_summary_workflow(focus: Optional[str] = None) -> Dict[str, Any]:
    """
    Retrieve chunks → summary LLM. Same idea as agent's summarize branch, without router cost.

    Returns keys: ok, answer, sources, automation_steps, message (on failure).
    """
    question = (focus or "").strip() or (
        "Summarize the key points of the uploaded documents. Include page references where useful."
    )
    k = 5
    retrieved = search_pdf(question, k=k)
    usable = _usable_chunks(retrieved)
    automation_steps: List[Dict[str, Any]] = [
        {
            "tool": "retrieve",
            "description": "Vector search for chunks relevant to the summary request.",
            "k": k,
            "chunk_count": len(usable),
        }
    ]

    if not usable:
        return {
            "ok": False,
            "answer": None,
            "sources": [],
            "automation_steps": automation_steps,
            "message": "No text chunks found — upload a readable PDF or adjust focus.",
        }

    sources = format_sources(usable)
    prompt = build_summary_prompt(question, usable)
    answer = get_ai_response(
        [
            {"role": "system", "content": "Summarize using the supplied PDF context only."},
            {"role": "user", "content": prompt},
        ]
    )

    automation_steps.append(
        {
            "tool": "llm",
            "description": "Generated summary text from retrieved PDF context.",
        }
    )

    return {
        "ok": True,
        "answer": answer,
        "sources": sources,
        "automation_steps": automation_steps,
    }


def notify_slack_incoming(url: str, text: str) -> Dict[str, Any]:
    """Slack Incoming Webhooks expect POST JSON: {\"text\": \"...\"}."""
    safe = (text or "")[:35000]
    return notify_webhook_json(url, {"text": safe})


def build_sheet_payload(
    summary: str,
    sources: List[Dict[str, Any]],
    focus: Optional[str],
) -> Dict[str, Any]:
    """Flat JSON for Google Apps Script / Zapier / Make — append a row from script."""
    slim = []
    for s in (sources or [])[:25]:
        slim.append(
            {
                "pdf_name": s.get("pdf_name"),
                "page": s.get("page"),
                "preview": ((s.get("text") or "")[:200]),
            }
        )
    return {
        "event": "pdf_summary_for_sheet",
        "summary": summary,
        "sources": slim,
        "focus": focus,
    }


def send_summary_email(
    subject: str,
    summary: str,
    sources: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Send plain-text email via SMTP (stdlib). Configure SMTP_* and EMAIL_* in .env."""
    from config import (
        EMAIL_FROM,
        EMAIL_TO,
        SMTP_HOST,
        SMTP_PASSWORD,
        SMTP_PORT,
        SMTP_USE_TLS,
        SMTP_USER,
    )

    if not SMTP_HOST or not EMAIL_FROM or not EMAIL_TO:
        return {
            "ok": False,
            "error": "smtp_not_configured",
            "detail": "Set SMTP_HOST, EMAIL_FROM, EMAIL_TO in environment (.env).",
        }

    lines = [summary or "", "", "--- Sources ---"]
    for s in (sources or [])[:35]:
        lines.append(f"- {s.get('pdf_name')} p.{s.get('page')}")
    body = "\n".join(lines)

    try:
        import smtplib
        from email.mime.text import MIMEText

        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = EMAIL_FROM
        recipients = [e.strip() for e in EMAIL_TO.split(",") if e.strip()]
        if not recipients:
            return {"ok": False, "error": "no_recipients", "detail": "EMAIL_TO is empty"}
        msg["To"] = ", ".join(recipients)

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=45) as server:
            if SMTP_USE_TLS:
                server.starttls()
            if SMTP_USER and SMTP_PASSWORD:
                server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(EMAIL_FROM, recipients, msg.as_string())

        return {"ok": True, "recipients": len(recipients)}
    except Exception as exc:
        return {"ok": False, "error": "smtp_send_failed", "detail": str(exc)}
