# PDF READER
# This module reads a PDF file and splits it into smaller chunks that are easier
# for the vector search engine to handle.
from pypdf import PdfReader


def load_pdf_text(file_path):
    """
    Read the whole PDF and return a list of page dictionaries.

    Each page dictionary contains:
    - 'page': page number (1-based)
    - 'text': extracted text for that page
    """
    reader = PdfReader(file_path)
    pages_text = []

    for page_num, page in enumerate(reader.pages, start=1):
        text = page.extract_text()
        pages_text.append({
            'page': page_num,
            'text': text
        })

    return pages_text


# IMPROVED CHUNKING WITH OVERLAP AND METADATA
# We break each page into smaller pieces so semantic search can work better.
# Overlap ensures that sentences are not split badly between chunks.
def chunk_text(pages_text, pdf_name="", chunk_size=500, overlap=100):
    chunks = []

    for page_data in pages_text:
        page_num = page_data['page']
        text = page_data['text']

        # Split page text into chunks with overlap
        for i in range(0, len(text), chunk_size - overlap):
            chunk = text[i:i + chunk_size]
            if chunk.strip():  # Only add non-empty chunks
                chunks.append({
                    'text': chunk,
                    'metadata': {
                        'pdf_name': pdf_name,
                        'page': page_num,
                        'start_pos': i,
                        'end_pos': i + len(chunk)
                    }
                })

    return chunks
