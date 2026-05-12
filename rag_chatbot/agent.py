"""
Day 17: smarter agent routing + safer multi-step behavior + richer step logs.

- LLM picks the tool from the user question (JSON). If parsing fails, keyword rules run.
- If vector search returns no usable text, we stop before the answer LLM and explain why.
- Each major step records k, retrieval count, and short chunk previews for debugging / UI.
"""
import json
import re
from typing import List, Dict, Tuple, Optional

from .vector_rag import get_all_pdf_names, search
from ai import get_ai_response

# Set False to use only keyword routing (faster, no extra API call).
USE_LLM_ROUTER = True

VALID_TOOLS = frozenset({"list_pdfs", "summarize_pdf", "search_pdf"})

SUMMARY_KEYWORDS = [
    "summarize", "summary", "summarise", "summarizing", "tl;dr", "tldr", "overview",
    "khulasa", "خلاصہ", "mukhtasar", "short summary",
]
LIST_KEYWORDS = [
    "list", "available", "which pdf", "pdfs available", "show pdfs", "uploaded files",
    "kaun se pdf", "kon se pdf", "pdf names", "documents loaded",
]


def decide_tool(question: str) -> str:
    """Keyword fallback: choose tool from simple phrase matches."""
    question_lower = question.lower()

    if any(keyword in question_lower for keyword in LIST_KEYWORDS):
        return "list_pdfs"

    if any(keyword in question_lower for keyword in SUMMARY_KEYWORDS):
        return "summarize_pdf"

    return "search_pdf"


def _parse_router_json(raw: str) -> Optional[str]:
    """Extract tool name from model output (JSON or loose match)."""
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```\s*$", "", text)
    try:
        data = json.loads(text)
        t = str(data.get("tool", "")).strip()
        if t in VALID_TOOLS:
            return t
    except (json.JSONDecodeError, TypeError):
        pass
    for name in VALID_TOOLS:
        if name in text:
            return name
    return None


def decide_tool_llm(question: str) -> Optional[str]:
    """Ask the LLM to emit only JSON: {\"tool\": \"...\"}. Returns None on failure."""
    router_messages = [
        {
            "role": "system",
            "content": (
                "You route the user message to exactly ONE tool. Reply with ONLY one JSON object, one line, no markdown:\n"
                '{"tool":"list_pdfs"} OR {"tool":"summarize_pdf"} OR {"tool":"search_pdf"}\n'
                "Meanings:\n"
                "- list_pdfs: user wants the names / list of PDFs currently loaded.\n"
                "- summarize_pdf: user wants a summary, overview, or TL;DR of document content.\n"
                "- search_pdf: default — specific Q&A or facts from the documents.\n"
                "Output nothing except that JSON object."
            ),
        },
        {"role": "user", "content": question[:4000]},
    ]
    raw = get_ai_response(router_messages)
    return _parse_router_json(raw)


def decide_tool_smart(question: str) -> Tuple[str, str]:
    """
    Returns (tool_name, routing_source) where routing_source is 'llm_router' or 'keyword_fallback'.
    """
    if USE_LLM_ROUTER:
        picked = decide_tool_llm(question)
        if picked:
            return picked, "llm_router"
    return decide_tool(question), "keyword_fallback"


def _nonempty_chunks(chunks: List[Dict]) -> List[Dict]:
    return [c for c in chunks if (c.get("text") or "").strip()]


def _chunk_previews(chunks: List[Dict], max_chars: int = 140, limit: int = 5) -> List[str]:
    out = []
    for c in chunks[:limit]:
        md = c.get("metadata") or {}
        snippet = (c.get("text") or "").replace("\n", " ").strip()[:max_chars]
        if len((c.get("text") or "")) > max_chars:
            snippet += "…"
        out.append(f"Page {md.get('page', '?')}: {snippet}")
    return out


def _search_step_dict(
    *,
    k: int,
    chunks: List[Dict],
    sources: List[Dict],
    description: str,
) -> Dict:
    """Single structured log entry for a retrieval step (Day 17 visibility)."""
    return {
        "tool": "search_pdf",
        "description": description,
        "k": k,
        "results_count": len(sources),
        "chunk_previews": _chunk_previews(chunks),
        "sources": sources,
    }


def format_sources(chunks: List[Dict]) -> List[Dict]:
    """Format search results into a list of source metadata objects."""
    sources = []
    for chunk in chunks:
        metadata = chunk["metadata"]
        source_info = {
            "pdf_name": metadata.get("pdf_name", "Unknown PDF"),
            "page": metadata.get("page", "Unknown page"),
            "start_pos": metadata.get("start_pos", 0),
            "end_pos": metadata.get("end_pos", 0),
            "text": chunk["text"][:250] + "..." if len(chunk["text"]) > 250 else chunk["text"],
        }
        sources.append(source_info)

    unique_sources = []
    seen = set()
    for source in sources:
        key = (source["pdf_name"], source["page"])
        if key not in seen:
            seen.add(key)
            unique_sources.append(source)

    return unique_sources


def search_pdf(query: str, k: int = 4) -> List[Dict]:
    """Search PDF chunks and return the top relevant chunks."""
    return search(query, k)


def get_pdf_list() -> List[str]:
    """Return the list of PDF files currently loaded in the index."""
    return get_all_pdf_names()


def build_agent_prompt(question: str, chunks: List[Dict]) -> str:
    """Create a prompt for the LLM using retrieved PDF context."""
    if not chunks:
        return (
            "You are an AI assistant with access to PDF document context. "
            "No relevant PDF pages were found for the question. Answer honestly."
        )

    context_parts = []
    for chunk in chunks:
        metadata = chunk["metadata"]
        context_parts.append(
            f"PDF: {metadata.get('pdf_name', 'Unknown')}, Page {metadata.get('page', '?')}: "
            f"{chunk['text']}"
        )

    context = "\n\n".join(context_parts)

    prompt = (
        "You are an AI assistant that answers questions using the provided PDF context. "
        "Use the context only and mention page references when you answer.\n\n"
        f"Context:\n{context}\n\n"
        f"Question: {question}\n\n"
        "Provide a concise answer and include the source pages you used."
    )

    return prompt


def build_summary_prompt(question: str, chunks: List[Dict]) -> str:
    """Create a prompt specifically for summarizing relevant PDF context."""
    if not chunks:
        return (
            "You are an AI assistant with access to PDF document context. "
            "No relevant PDF pages were found for the question. Answer honestly."
        )

    context_parts = []
    for chunk in chunks:
        metadata = chunk["metadata"]
        context_parts.append(
            f"PDF: {metadata.get('pdf_name', 'Unknown')}, Page {metadata.get('page', '?')}: "
            f"{chunk['text']}"
        )

    context = "\n\n".join(context_parts)

    prompt = (
        "You are an AI assistant tasked with summarizing PDF content. "
        "Use the context only and provide a short, clear summary with references to pages.\n\n"
        f"Context:\n{context}\n\n"
        f"Summarize the following information for the question: {question}."
    )

    return prompt


def run_agent(question: str) -> Dict:
    """Run the agent workflow and return the final answer with steps."""
    tool_name, route_src = decide_tool_smart(question)
    steps: List[Dict] = []

    steps.append(
        {
            "tool": "router",
            "description": f'Selected "{tool_name}" ({route_src}).',
            "chosen_tool": tool_name,
            "routing": route_src,
        }
    )

    if tool_name == "list_pdfs":
        pdfs = get_pdf_list()
        answer = "Currently loaded PDFs are: " + ", ".join(pdfs) if pdfs else "No PDFs are currently loaded."
        steps.append(
            {
                "tool": "list_pdfs",
                "description": "Listed all PDF files currently loaded in the search index.",
                "results_count": len(pdfs),
            }
        )
        return {
            "answer": answer,
            "sources": [],
            "steps": steps,
        }

    if tool_name == "summarize_pdf":
        k = 5
        step_result = search_pdf(question, k=k)
        usable = _nonempty_chunks(step_result)
        sources = format_sources(usable)
        steps.append(
            _search_step_dict(
                k=k,
                chunks=usable,
                sources=sources,
                description="Retrieved the most relevant PDF pages before summarization.",
            )
        )

        if not usable:
            steps.append(
                {
                    "tool": "guard",
                    "description": "No text chunks retrieved — skipped answer LLM to avoid guessing.",
                }
            )
            return {
                "answer": (
                    "Mujhe PDF se koi readable chunk nahi mila. Pehle relevant PDF upload karein, "
                    "ya sawal thoda detail mein poochhein."
                ),
                "sources": [],
                "steps": steps,
            }

        prompt = build_summary_prompt(question, usable)
        answer = get_ai_response(
            [
                {"role": "system", "content": "Summarize using the supplied PDF context only."},
                {"role": "user", "content": prompt},
            ]
        )

        steps.append(
            {
                "tool": "llm",
                "description": "Created a concise summary from the retrieved PDF pages.",
            }
        )

        return {
            "answer": answer,
            "sources": sources,
            "steps": steps,
        }

    # Default: Q&A search
    k = 4
    step_result = search_pdf(question, k=k)
    usable = _nonempty_chunks(step_result)
    sources = format_sources(usable)
    steps.append(
        _search_step_dict(
            k=k,
            chunks=usable,
            sources=sources,
            description="Retrieved the most relevant PDF pages for the user question.",
        )
    )

    if not usable:
        steps.append(
            {
                "tool": "guard",
                "description": "No text chunks retrieved — skipped answer LLM to avoid guessing.",
            }
        )
        return {
            "answer": (
                "Is sawal ke liye index se koi text match nahi aaya. PDF upload / re-upload karke try karein, "
                "ya alfaaz badal kar dobara poochhein."
            ),
            "sources": [],
            "steps": steps,
        }

    prompt = build_agent_prompt(question, usable)
    answer = get_ai_response(
        [
            {"role": "system", "content": "Answer using the supplied PDF context only."},
            {"role": "user", "content": prompt},
        ]
    )
    steps.append(
        {
            "tool": "llm",
            "description": "Generated the final response from the retrieved PDF context.",
        }
    )

    return {
        "answer": answer,
        "sources": sources,
        "steps": steps,
    }
