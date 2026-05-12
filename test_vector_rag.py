from pathlib import Path

from rag_chatbot.rag import load_pdf_text, chunk_text
from rag_chatbot.vector_rag import build_index, ask

pdf_path = Path(__file__).resolve().parent / "rag_chatbot" / "ai_notes.pdf"
text = load_pdf_text(str(pdf_path))
chunks = chunk_text(text)

build_index(chunks)

while True:
    q = input("Ask: ")

    if q == "exit":
        break

    print(ask(q))