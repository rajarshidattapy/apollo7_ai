"""Extract plain script text from .txt / .docx / .pdf uploads."""

from __future__ import annotations

import html
import io
import re
import zipfile
from pathlib import Path

from app.core.errors import AppError

ALLOWED_EXTENSIONS = {".txt", ".docx", ".pdf"}
ALLOWED_MIME_HINTS = {
    "text/plain",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",
    "application/octet-stream",
}


def normalize_script_text(text: str) -> str:
    """Keep paragraph structure for screenplays; tidy whitespace."""
    text = html.unescape(text.replace("\r\n", "\n").replace("\r", "\n"))
    lines = [line.rstrip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def detect_extension(filename: str, mime_type: str | None = None) -> str:
    ext = Path(filename).suffix.lower()
    if ext in ALLOWED_EXTENSIONS:
        return ext
    mime = (mime_type or "").lower()
    if mime == "application/pdf":
        return ".pdf"
    if "wordprocessingml" in mime or mime == "application/msword":
        return ".docx"
    if mime.startswith("text/plain") or mime == "text/markdown":
        return ".txt"
    raise AppError(
        code="UNSUPPORTED_SCRIPT_FILE",
        message="Upload a .txt, .docx, or .pdf script file.",
        status_code=422,
        details={"filename": filename, "mime_type": mime_type},
    )


def parse_script_file(
    *,
    filename: str,
    content: bytes,
    mime_type: str | None = None,
) -> tuple[str, str]:
    """
    Returns (normalized_text, resolved_mime_type).
    """
    if not content:
        raise AppError(
            code="EMPTY_SCRIPT_FILE",
            message="Uploaded script file is empty.",
            status_code=422,
        )

    ext = detect_extension(filename, mime_type)
    if ext == ".txt":
        text = content.decode("utf-8", errors="replace")
        resolved_mime = "text/plain"
    elif ext == ".docx":
        text = _parse_docx(content)
        resolved_mime = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    elif ext == ".pdf":
        text = _parse_pdf(content)
        resolved_mime = "application/pdf"
    else:
        raise AppError(
            code="UNSUPPORTED_SCRIPT_FILE",
            message="Upload a .txt, .docx, or .pdf script file.",
            status_code=422,
        )

    normalized = normalize_script_text(text)
    if not normalized:
        raise AppError(
            code="SCRIPT_PARSE_EMPTY",
            message="Could not extract any text from the uploaded script file.",
            status_code=422,
            details={"filename": filename},
        )
    return normalized, resolved_mime


def _parse_docx(content: bytes) -> str:
    try:
        from docx import Document
    except ImportError as exc:
        raise AppError(
            code="PARSER_UNAVAILABLE",
            message="python-docx is not installed on the server.",
            status_code=500,
        ) from exc

    try:
        document = Document(io.BytesIO(content))
    except Exception:
        # Fallback: unzip Word XML if python-docx rejects the file
        return _parse_docx_xml_fallback(content)

    paragraphs = [p.text.strip() for p in document.paragraphs if p.text and p.text.strip()]
    if paragraphs:
        return "\n\n".join(paragraphs)
    return _parse_docx_xml_fallback(content)


def _parse_docx_xml_fallback(content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
    except Exception as exc:
        raise AppError(
            code="SCRIPT_PARSE_FAILED",
            message="Failed to parse DOCX script file.",
            status_code=422,
        ) from exc

    text = re.sub(r"</w:p>", "\n", xml)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text)


def _parse_pdf(content: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise AppError(
            code="PARSER_UNAVAILABLE",
            message="pypdf is not installed on the server.",
            status_code=500,
        ) from exc

    try:
        reader = PdfReader(io.BytesIO(content))
        chunks: list[str] = []
        for page in reader.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                chunks.append(page_text)
    except Exception as exc:
        raise AppError(
            code="SCRIPT_PARSE_FAILED",
            message="Failed to parse PDF script file.",
            status_code=422,
        ) from exc

    return "\n\n".join(chunks)
