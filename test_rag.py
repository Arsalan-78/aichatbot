from pathlib import Path

from rag_chatbot.rag import load_pdf_text, chunk_text
from rag_chatbot.vector_rag import build_index, ask

pdf_path = Path(__file__).resolve().parent / "rag_chatbot" / "ai_notes.pdf"

# 1. PDF load karo
text = load_pdf_text(str(pdf_path))

# 2. chunks banao
chunks = chunk_text(text)

# 3. vector index banao
build_index(chunks)

# 4. question pucho
while True:
    q = input("Ask: ")

    if q == "exit":
        break

    print("\nAI:", ask(q))
    print()
