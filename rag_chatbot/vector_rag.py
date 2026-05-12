from sentence_transformers import SentenceTransformer
import faiss
import numpy as np
import sys
import os
from typing import List
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from ai import get_ai_response

# Load an embeddings model for converting text into fixed-size vectors.
model = SentenceTransformer("all-MiniLM-L6-v2")

# Global vector index and chunk storage.
# Each chunk now contains both text and metadata for better results.
index = None
chunks_store = []  # Now stores dicts: {'text': str, 'metadata': dict}


def get_embeddings(text_list):
    """
    Convert a list of strings into embedding vectors.
    """
    return model.encode(text_list)


def build_index(chunks):
    """
    Build the FAISS index from PDF chunks.

    Args:
        chunks: list of dicts, each with 'text' and 'metadata'.
    """
    global index, chunks_store

    if not chunks:
        raise ValueError("Chunks empty")

    chunks_store = chunks  # Each chunk is {'text': ..., 'metadata': ...}

    # Extract only the text values for embeddings.
    texts = [chunk['text'] for chunk in chunks]
    vectors = get_embeddings(texts)
    vectors = np.array(vectors, dtype="float32")

    # Create a vector index with L2 (Euclidean) distance.
    index = faiss.IndexFlatL2(vectors.shape[1])
    index.add(vectors)


def clear_index():
    """Clear the current search index and chunk store."""
    global index, chunks_store
    index = None
    chunks_store = []


def search(query, k=3):
    global index

    if index is None:
        raise Exception("Index not built yet")

    query_vec = get_embeddings([query])
    query_vec = np.array(query_vec, dtype="float32")

    distances, indices = index.search(query_vec, k)

    # Return chunks with metadata
    results = []
    for i in indices[0]:
        if i < len(chunks_store):
            results.append(chunks_store[i])

    return results


def ask(query):
    """
    Create the AI prompt using the most relevant chunks.

    The returned answer should use only the retrieved context and
    mention page references when appropriate.
    """
    relevant_chunks = search(query)

    # Build context with metadata so the AI can reference page numbers.
    context_parts = []
    for chunk in relevant_chunks:
        metadata = chunk['metadata']
        context_parts.append(f"PDF: {metadata['pdf_name']}, Page {metadata['page']} (pos {metadata['start_pos']}-{metadata['end_pos']}): {chunk['text']}")

    context = "\n\n".join(context_parts)

    messages = [
        {
            "role": "system",
            "content": f"Answer only from this context. Include page references when relevant:\n{context}"
        },
        {
            "role": "user",
            "content": query
        }
    ]

    answer = get_ai_response(messages)

    # Create detailed source information with text chunks
    sources = []
    for chunk in relevant_chunks:
        metadata = chunk['metadata']
        source_info = {
            'pdf_name': metadata['pdf_name'],
            'page': metadata['page'],
            'start_pos': metadata['start_pos'],
            'end_pos': metadata['end_pos'],
            'text': chunk['text'][:200] + '...' if len(chunk['text']) > 200 else chunk['text']  # Preview text
        }
        sources.append(source_info)

    # Remove duplicates based on pdf_name and page
    unique_sources = []
    seen = set()
    for source in sources:
        key = (source['pdf_name'], source['page'])
        if key not in seen:
            seen.add(key)
            unique_sources.append(source)

    return {
        "answer": answer,
        "sources": unique_sources
    }


def get_all_pdf_names() -> List[str]:
    """Return distinct PDF filenames currently loaded in the vector index."""
    pdf_names = {chunk['metadata'].get('pdf_name', 'Unknown PDF') for chunk in chunks_store}
    return sorted(pdf_names)
