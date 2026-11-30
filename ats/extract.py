"""Read plain text out of an uploaded PDF or Word resume."""

from __future__ import annotations

import docx
import PyPDF2


def pdf_text(file) -> str:
    reader = PyPDF2.PdfReader(file)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def docx_text(file) -> str:
    document = docx.Document(file)
    return "\n".join(p.text for p in document.paragraphs)


def resume_text(file, filename: str) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        return pdf_text(file)
    if name.endswith(".docx"):
        return docx_text(file)
    if name.endswith(".txt"):
        data = file.read()
        return data.decode("utf-8", errors="replace") if isinstance(data, bytes) else data
    raise ValueError("Please upload a PDF, DOCX or TXT file.")
