import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import (
    AUTOMATION_WEBHOOK_URL,
    SHEETS_WEB_APP_URL,
    SLACK_INCOMING_WEBHOOK_URL,
)

from .rag import load_pdf_text, chunk_text
from .vector_rag import build_index, ask, clear_index
from .agent import run_agent
from .workflow import (
    build_sheet_payload,
    is_allowed_webhook_url,
    notify_slack_incoming,
    notify_webhook_json,
    run_pdf_summary_workflow,
    send_summary_email,
)

app = FastAPI()

base_dir = Path(__file__).resolve().parent
uploaded_pdfs = [p.name for p in base_dir.glob('*.pdf') if p.suffix.lower() == '.pdf']
pdf_ready = False


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        routes=app.routes,
    )

    schema_name = "Body_upload_pdf_upload_pdf_post"
    component = openapi_schema.get("components", {}).get("schemas", {}).get(schema_name)
    if component and "properties" in component:
        files_schema = component["properties"].get("files")
        if files_schema and "items" in files_schema:
            files_schema["items"]["format"] = "binary"
            files_schema["items"].pop("contentMediaType", None)

    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi


def rebuild_index_for_uploaded_pdfs():
    global pdf_ready
    all_chunks = []
    for pdf_name in uploaded_pdfs:
        pdf_path = base_dir / pdf_name
        if not pdf_path.exists():
            continue
        pages_text = load_pdf_text(str(pdf_path))
        chunks = chunk_text(pages_text, pdf_name=pdf_name)
        all_chunks.extend(chunks)

    if all_chunks:
        build_index(all_chunks)
        pdf_ready = True
    else:
        clear_index()
        pdf_ready = False


if uploaded_pdfs:
    rebuild_index_for_uploaded_pdfs()


def _cors_allow_origins() -> List[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if raw == "*":
        return ["*"]
    if raw:
        return [x.strip() for x in raw.split(",") if x.strip()]
    return [
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ]


_origins = _cors_allow_origins()
_use_cred = False if _origins == ["*"] else True

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=_use_cred,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "pdf_ready": pdf_ready}


@app.post("/upload-pdf")
async def upload_pdf(
    files: List[UploadFile] = File(
        ..., description="Upload one or more PDF files.", media_type="application/pdf"
    )
):
    """
    Receive multiple PDF uploads, save them, extract text, chunk them, and build the vector index.
    """
    global pdf_ready, uploaded_pdfs

    all_chunks = []

    for file in files:
        safe_name = Path(file.filename).name
        pdf_path = base_dir / safe_name

        # Save uploaded file into the rag_chatbot folder.
        with open(pdf_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Extract text page-by-page from the PDF.
        pages_text = load_pdf_text(str(pdf_path))

        # Create overlapped chunks with metadata (including PDF name).
        chunks = chunk_text(pages_text, pdf_name=safe_name)
        all_chunks.extend(chunks)

        # Track uploaded PDFs
        if safe_name not in uploaded_pdfs:
            uploaded_pdfs.append(safe_name)

    # Build the vector search index from all chunks.
    build_index(all_chunks)

    pdf_ready = True

    return {
        "message": f"{len(files)} PDF(s) uploaded successfully",
        "uploaded_pdfs": uploaded_pdfs
    }


@app.get("/uploaded-pdfs")
def get_uploaded_pdfs():
    """Return the list of currently uploaded PDFs."""
    return {
        "uploaded_pdfs": uploaded_pdfs,
        "pdf_ready": pdf_ready
    }


@app.delete("/uploaded-pdf/{pdf_name}")
def delete_uploaded_pdf(pdf_name: str):
    """Delete a previously uploaded PDF and rebuild the vector index."""
    global uploaded_pdfs, pdf_ready

    safe_name = Path(pdf_name).name
    pdf_path = base_dir / safe_name

    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF not found")

    try:
        pdf_path.unlink()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Failed to delete PDF: {exc}")

    if safe_name in uploaded_pdfs:
        uploaded_pdfs.remove(safe_name)

    rebuild_index_for_uploaded_pdfs()

    return {
        "message": f"{safe_name} removed successfully.",
        "uploaded_pdfs": uploaded_pdfs,
        "pdf_ready": pdf_ready
    }


@app.get("/pdf/{pdf_name}")
def get_pdf(pdf_name: str):
    """Serve a PDF file for viewing in browser."""
    safe_name = Path(pdf_name).name
    pdf_path = base_dir / safe_name

    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF not found")

    return FileResponse(
        path=pdf_path,
        media_type='application/pdf',
        headers={
            'Content-Disposition': f'inline; filename="{safe_name}"'
        }
    )


class ChatRequest(BaseModel):
    question: str

class AgentRequest(BaseModel):
    question: str


class WorkflowSummaryRequest(BaseModel):
    """Day 18: summary pipeline + optional outbound notifications (webhook, Slack, email, sheet)."""

    focus: Optional[str] = Field(None, description="Optional topic to steer the summary.")
    notify: bool = Field(False, description="POST full JSON payload to generic webhook (Zapier, n8n, …).")
    webhook_url: Optional[str] = Field(
        None,
        description="Overrides AUTOMATION_WEBHOOK_URL from .env when notify=true.",
    )
    notify_slack: bool = Field(False, description="POST Slack-formatted message to Slack Incoming Webhook.")
    slack_webhook_url: Optional[str] = Field(
        None,
        description="Overrides SLACK_INCOMING_WEBHOOK_URL from .env.",
    )
    notify_email: bool = Field(False, description="Email summary via SMTP (configure EMAIL_* / SMTP_* in .env).")
    notify_sheet: bool = Field(
        False,
        description="POST compact JSON for Google Apps Script / integrations that append rows.",
    )
    sheet_webhook_url: Optional[str] = Field(
        None,
        description="Overrides SHEETS_WEB_APP_URL / GOOGLE_APPS_SCRIPT_URL from .env.",
    )


class WebhookPingRequest(BaseModel):
    url: str


@app.post("/workflow/summary")
def workflow_summary(req: WorkflowSummaryRequest):
    """
    Run the PDF summary pipeline (retrieve → LLM), then optionally notify:
    generic webhook, Slack, SMTP email, or sheet-oriented JSON POST.
    """
    if not pdf_ready:
        raise HTTPException(status_code=400, detail="Upload PDF first")

    result = run_pdf_summary_workflow(req.focus)

    response: Dict[str, Any] = {
        "answer": result.get("answer"),
        "sources": result.get("sources", []),
        "automation_steps": result.get("automation_steps", []),
        "notifications": {},
        "notification": None,
    }

    if not result.get("ok"):
        response["error"] = result.get("message", "workflow_failed")
        return response

    answer = result["answer"]
    sources = result["sources"]
    notifications: Dict[str, Any] = {}

    if req.notify:
        url = (req.webhook_url or "").strip() or (AUTOMATION_WEBHOOK_URL or "")
        if not url:
            raise HTTPException(
                status_code=400,
                detail="notify=true requires webhook_url in the body or AUTOMATION_WEBHOOK_URL in .env",
            )
        payload = {
            "event": "pdf_summary_completed",
            "summary": answer,
            "sources": sources,
            "focus": req.focus,
        }
        notifications["webhook"] = notify_webhook_json(url, payload)

    if req.notify_slack:
        slack_url = (req.slack_webhook_url or "").strip() or (SLACK_INCOMING_WEBHOOK_URL or "")
        if not slack_url:
            raise HTTPException(
                status_code=400,
                detail="notify_slack requires slack_webhook_url or SLACK_INCOMING_WEBHOOK_URL in .env",
            )
        slack_text = f"*PDF summary*\n\n{answer}"
        notifications["slack"] = notify_slack_incoming(slack_url, slack_text)

    if req.notify_email:
        notifications["email"] = send_summary_email(
            subject="PDF summary (automation)",
            summary=answer or "",
            sources=sources,
        )

    if req.notify_sheet:
        sheet_url = (req.sheet_webhook_url or "").strip() or (SHEETS_WEB_APP_URL or "")
        if not sheet_url:
            raise HTTPException(
                status_code=400,
                detail="notify_sheet requires sheet_webhook_url or SHEETS_WEB_APP_URL / GOOGLE_APPS_SCRIPT_URL in .env",
            )
        sheet_payload = build_sheet_payload(answer or "", sources, req.focus)
        notifications["sheet"] = notify_webhook_json(sheet_url, sheet_payload)

    response["notifications"] = notifications
    response["notification"] = notifications.get("webhook")

    return response


@app.post("/workflow/ping-webhook")
def workflow_ping_webhook(body: WebhookPingRequest):
    """Send a small JSON ping — use webhook.site or similar to verify outbound automation."""
    url = (body.url or "").strip()
    if not is_allowed_webhook_url(url):
        raise HTTPException(status_code=400, detail="Invalid webhook URL (use http/https with a host).")
    return notify_webhook_json(url, {"event": "ping", "message": "Day 18 webhook test OK"})


@app.post("/chat")
def chat(req: ChatRequest):
    """
    Receive a user question and return the AI answer from PDF context.
    """

    if not pdf_ready:
        return {
            "error": "Upload PDF first"
        }

    result = ask(req.question)

    return {
        "answer": result.get("answer", ""),
        "sources": result.get("sources", [])
    }

@app.post("/agent")
def agent(req: AgentRequest):
    """
    Run the AI agent workflow and return the final answer with reasoning steps.
    """

    if not pdf_ready:
        return {
            "error": "Upload PDF first"
        }

    result = run_agent(req.question)
    return result


_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
_SERVE_FRONTEND = os.getenv("SERVE_FRONTEND", "true").lower() in ("1", "true", "yes")

if _SERVE_FRONTEND and _FRONTEND_DIR.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=str(_FRONTEND_DIR), html=True),
        name="frontend",
    )
else:

    @app.get("/")
    def home_json():
        return {"message": "RAG Chatbot API", "docs": "/docs", "health": "/health"}