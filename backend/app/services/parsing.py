import csv
import io
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".md", ".markdown", ".txt", ".csv"}


class DocumentParseError(Exception):
    """Raised when an uploaded document cannot be parsed or is unsupported."""


@dataclass(frozen=True)
class ParsedSection:
    page_number: int
    section_title: str
    text: str


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    page_number: int
    section_title: str
    content: str
    token_count: int


def is_supported_filename(filename: str) -> bool:
    return Path(filename).suffix.lower() in SUPPORTED_EXTENSIONS


def parse_document_bytes(filename: str, data: bytes) -> tuple[list[ParsedSection], int]:
    """Parse raw file bytes into page- and section-annotated text blocks."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DocumentParseError(f"Unsupported file extension: '{ext or 'none'}'.")

    if not data:
        raise DocumentParseError("Uploaded file is empty.")

    if ext == ".pdf":
        return _parse_pdf(data)
    if ext == ".docx":
        return _parse_docx(data)
    if ext in {".md", ".markdown"}:
        return _parse_markdown(data)
    if ext == ".csv":
        return _parse_csv(data)
    return _parse_plain_text(data)


def _parse_pdf(data: bytes) -> tuple[list[ParsedSection], int]:
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise DocumentParseError(f"Invalid PDF file: {exc}") from exc

    sections: list[ParsedSection] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            sections.append(ParsedSection(page_number=idx, section_title=f"Page {idx}", text=text))

    if not sections:
        raise DocumentParseError("No extractable text found in PDF.")
    return sections, len(reader.pages)


def _parse_docx(data: bytes) -> tuple[list[ParsedSection], int]:
    try:
        doc = DocxDocument(io.BytesIO(data))
    except Exception as exc:
        raise DocumentParseError(f"Invalid DOCX file: {exc}") from exc

    sections: list[ParsedSection] = []
    current_title = "Document"
    buffer: list[str] = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = para.style.name if para.style else ""
        if style_name.startswith("Heading"):
            if buffer:
                sections.append(
                    ParsedSection(page_number=1, section_title=current_title, text="\n".join(buffer))
                )
                buffer.clear()
            current_title = text[:250]
        else:
            buffer.append(text)

    if buffer:
        sections.append(
            ParsedSection(page_number=1, section_title=current_title, text="\n".join(buffer))
        )

    if not sections:
        raise DocumentParseError("No extractable text found in DOCX.")
    return sections, 1


def _parse_markdown(data: bytes) -> tuple[list[ParsedSection], int]:
    text = data.decode("utf-8", errors="replace")
    sections: list[ParsedSection] = []
    current_title = "Overview"
    buffer: list[str] = []

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if buffer:
                body = "\n".join(buffer).strip()
                if body:
                    sections.append(
                        ParsedSection(page_number=1, section_title=current_title, text=body)
                    )
                buffer.clear()
            current_title = stripped.lstrip("#").strip()[:250] or "Section"
        else:
            buffer.append(line)

    if buffer:
        body = "\n".join(buffer).strip()
        if body:
            sections.append(ParsedSection(page_number=1, section_title=current_title, text=body))

    if not sections:
        raise DocumentParseError("Markdown document contains no readable content.")
    return sections, 1


def _parse_csv(data: bytes) -> tuple[list[ParsedSection], int]:
    decoded = data.decode("utf-8", errors="replace")
    rows = list(csv.reader(io.StringIO(decoded)))
    if not rows:
        raise DocumentParseError("CSV file is empty.")
    headers = rows[0]
    formatted_rows = []
    for row in rows[1:]:
        pairs = [f"{headers[i] if i < len(headers) else f'col_{i}'}: {val}" for i, val in enumerate(row)]
        formatted_rows.append(" | ".join(pairs))
    body = "\n".join(formatted_rows) or ", ".join(headers)
    return [ParsedSection(page_number=1, section_title="Tabular Data", text=body)], 1


def _parse_plain_text(data: bytes) -> tuple[list[ParsedSection], int]:
    text = data.decode("utf-8", errors="replace").strip()
    if not text:
        raise DocumentParseError("Text document is empty.")
    return [ParsedSection(page_number=1, section_title="Body", text=text)], 1


def chunk_sections(
    sections: list[ParsedSection],
    *,
    max_chars: int = 900,
    overlap_chars: int = 150,
) -> list[TextChunk]:
    """Split parsed sections into overlapping chunks while preserving provenance."""
    chunks: list[TextChunk] = []
    chunk_index = 0

    for section in sections:
        text = " ".join(section.text.split())
        if not text:
            continue

        start = 0
        text_len = len(text)
        while start < text_len:
            end = min(start + max_chars, text_len)
            if end < text_len:
                last_space = text.rfind(" ", start, end)
                if last_space > start + (max_chars // 2):
                    end = last_space

            piece = text[start:end].strip()
            if piece:
                chunks.append(
                    TextChunk(
                        chunk_index=chunk_index,
                        page_number=section.page_number,
                        section_title=section.section_title,
                        content=piece,
                        token_count=max(1, len(piece.split())),
                    )
                )
                chunk_index += 1

            if end >= text_len:
                break
            start = max(end - overlap_chars, start + 1)

    return chunks
