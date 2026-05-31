import json
import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader
from docx import Document as DocxDocument

from app.config import settings
from app.models.schemas import DocumentCategory, DocumentInfo
from app.services.document_insights import generate_insights
from app.services.retrieval import is_reference_section, split_text_by_sections
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)

REGISTRY_FILE = settings.data_dir / "documents_registry.json"
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
UNSUPPORTED_LEGACY = {".doc"}


def _load_registry() -> dict[str, dict]:
    if not REGISTRY_FILE.exists():
        return {}
    with open(REGISTRY_FILE, encoding="utf-8") as f:
        return json.load(f)


def _save_registry(registry: dict[str, dict]) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
        json.dump(registry, f, indent=2, default=str)


def _chunk_text(
    text: str,
    page: int | None = None,
    section: str = "Document",
    is_reference: bool = False,
) -> list[dict]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []

    size = settings.chunk_size
    overlap = settings.chunk_overlap
    chunks: list[dict] = []
    start = 0
    index = 0

    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start, end)
            if boundary > start + size // 2:
                end = boundary

        chunk_text = text[start:end].strip()
        if chunk_text:
            chunks.append(
                {
                    "index": index,
                    "text": chunk_text,
                    "page": page,
                    "section": section,
                    "is_reference": is_reference,
                    "char_start": start,
                    "char_end": end,
                }
            )
            index += 1

        if end >= len(text):
            break
        start = max(end - overlap, start + 1)

    return chunks


def _normalize_chunk_indices(chunks: list[dict]) -> list[dict]:
    for i, chunk in enumerate(chunks):
        chunk["index"] = i
    return chunks


def _chunks_from_page_text(page_num: int, page_text: str) -> list[dict]:
    sections = split_text_by_sections(page_text)
    page_chunks: list[dict] = []
    for section_title, section_body in sections:
        is_ref = is_reference_section(section_title, section_body)
        section_chunks = _chunk_text(
            section_body,
            page=page_num,
            section=section_title,
            is_reference=is_ref,
        )
        page_chunks.extend(section_chunks)
        logger.info(
            "Page %d section %r → %d chunk(s) (reference=%s)",
            page_num,
            section_title,
            len(section_chunks),
            is_ref,
        )
    return page_chunks


def _load_pdf_pages_pymupdf(path: Path) -> list[tuple[int, str]]:
    import fitz

    doc = fitz.open(str(path))
    pages: list[tuple[int, str]] = []
    logger.info("PDF loading (PyMuPDF): %s — %d page(s)", path.name, len(doc))
    for page_num, page in enumerate(doc, start=1):
        text = (page.get_text("text") or "").strip()
        logger.info(
            "  Page %d: %d characters extracted | preview: %.80s…",
            page_num,
            len(text),
            text.replace("\n", " ") if text else "(empty)",
        )
        pages.append((page_num, text))
    doc.close()
    return pages


def _load_pdf_pages_pypdf(path: Path) -> list[tuple[int, str]]:
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ValueError(
                "PDF is password-protected. Remove the password and upload again."
            ) from exc

    pages: list[tuple[int, str]] = []
    logger.info("PDF loading (pypdf): %s — %d page(s)", path.name, len(reader.pages))
    for page_num, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        logger.info(
            "  Page %d: %d characters extracted | preview: %.80s…",
            page_num,
            len(text),
            text.replace("\n", " ") if text else "(empty)",
        )
        pages.append((page_num, text))
    return pages


def _extract_pdf(path: Path) -> tuple[list[dict], int]:
    pages: list[tuple[int, str]] = []
    try:
        pages = _load_pdf_pages_pymupdf(path)
    except Exception as exc:
        logger.warning("PyMuPDF failed for %s: %s — falling back to pypdf", path.name, exc)
        try:
            pages = _load_pdf_pages_pypdf(path)
        except Exception as pypdf_exc:
            raise ValueError(f"Could not read PDF file: {pypdf_exc}") from pypdf_exc

    empty_pages = [p for p, t in pages if not t.strip()]
    if empty_pages:
        logger.warning("PDF %s has empty text on page(s): %s", path.name, empty_pages)

    all_chunks: list[dict] = []
    for page_num, page_text in pages:
        if not page_text.strip():
            continue
        all_chunks.extend(_chunks_from_page_text(page_num, page_text))

    all_chunks = _normalize_chunk_indices(all_chunks)
    logger.info(
        "PDF chunk summary: %s — %d total chunk(s) from %d page(s)",
        path.name,
        len(all_chunks),
        len(pages),
    )

    if not all_chunks:
        raise ValueError(
            "No extractable text in this PDF. It may be a scanned image-only document. "
            "Save/export as a text-based PDF or run OCR, then upload again."
        )
    return all_chunks, len(pages)


def _extract_docx(path: Path) -> tuple[list[dict], int | None]:
    try:
        doc = DocxDocument(str(path))
    except Exception as exc:
        raise ValueError(
            f"Could not read Word file. Use .docx format (not legacy .doc): {exc}"
        ) from exc

    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    tables = []
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                tables.append(" | ".join(cells))
    full_text = "\n".join(paragraphs + tables)
    sections = split_text_by_sections(full_text)
    chunks: list[dict] = []
    for section_title, section_body in sections:
        is_ref = is_reference_section(section_title, section_body)
        chunks.extend(
            _chunk_text(section_body, page=None, section=section_title, is_reference=is_ref)
        )
    return _normalize_chunk_indices(chunks), None


def _extract_plain(path: Path) -> tuple[list[dict], int | None]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    sections = split_text_by_sections(text)
    chunks: list[dict] = []
    for section_title, section_body in sections:
        is_ref = is_reference_section(section_title, section_body)
        chunks.extend(
            _chunk_text(section_body, page=None, section=section_title, is_reference=is_ref)
        )
    return _normalize_chunk_indices(chunks), None


def extract_document(path: Path) -> tuple[list[dict], int | None]:
    suffix = path.suffix.lower()
    if suffix in UNSUPPORTED_LEGACY:
        raise ValueError(
            "Legacy .doc files are not supported. Open in Microsoft Word and "
            "Save As .docx, or export to PDF, then upload."
        )
    if suffix == ".pdf":
        return _extract_pdf(path)
    if suffix == ".docx":
        return _extract_docx(path)
    if suffix in {".txt", ".md"}:
        return _extract_plain(path)
    raise ValueError(
        f"Unsupported file type '{suffix}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
    )


class DocumentRegistry:
    def list_documents(self) -> list[DocumentInfo]:
        registry = _load_registry()
        return [DocumentInfo(**item) for item in registry.values()]

    def get_document(self, document_id: str) -> DocumentInfo | None:
        registry = _load_registry()
        item = registry.get(document_id)
        return DocumentInfo(**item) if item else None

    def find_by_filename(self, filename: str) -> str | None:
        registry = _load_registry()
        for doc_id, meta in registry.items():
            if meta.get("filename") == filename:
                return doc_id
        return None

    def ingest_file(
        self,
        file_path: Path,
        original_filename: str,
        title: str,
        category: DocumentCategory,
        department: str | None,
        tags: list[str],
        stored_filename: str | None = None,
    ) -> DocumentInfo:
        existing_id = self.find_by_filename(original_filename)
        if existing_id:
            logger.info(
                "Re-upload detected for %r — removing old index %s and rebuilding vectors",
                original_filename,
                existing_id,
            )
            self.delete_document(existing_id)

        document_id = str(uuid.uuid4())
        logger.info("Starting ingestion: %s (id=%s)", original_filename, document_id)
        chunks, page_count = extract_document(file_path)
        if not chunks:
            raise ValueError("No extractable text found in document.")

        logger.info("Chunk creation complete: %d chunk(s) for %s", len(chunks), original_filename)

        vector_meta = {
            "filename": original_filename,
            "title": title,
            "category": category.value,
            "department": department or "",
            "tags": ",".join(tags),
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
        }
        chunk_count = get_vector_store().add_chunks(document_id, chunks, vector_meta)
        total_indexed = get_vector_store().count_total_chunks()
        logger.info(
            "ChromaDB indexed %d chunk(s) for document %s | total chunks in store: %d",
            chunk_count,
            document_id,
            total_indexed,
        )

        sample_texts = [c["text"] for c in chunks[:8]]
        generate_insights(document_id, title, sample_texts)

        info = DocumentInfo(
            id=document_id,
            filename=original_filename,
            title=title,
            category=category,
            department=department,
            tags=tags,
            page_count=page_count,
            chunk_count=chunk_count,
            file_size_bytes=file_path.stat().st_size,
            uploaded_at=datetime.now(timezone.utc),
            status="indexed",
        )

        registry = _load_registry()
        entry = info.model_dump(mode="json")
        if stored_filename:
            entry["stored_filename"] = stored_filename
        registry[document_id] = entry
        _save_registry(registry)
        return info

    def delete_document(self, document_id: str) -> bool:
        registry = _load_registry()
        if document_id not in registry:
            return False

        get_vector_store().delete_document(document_id)
        stored_name = registry[document_id].get("stored_filename")
        if stored_name:
            stored_path = settings.uploads_dir / stored_name
            if stored_path.exists():
                stored_path.unlink()

        del registry[document_id]
        _save_registry(registry)
        logger.info("Deleted document %s from registry and vector store", document_id)
        return True


document_registry = DocumentRegistry()
