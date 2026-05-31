import json
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.auth import get_current_user
from app.config import settings
from app.models.schemas import DocumentCategory, DocumentInfo
from app.services.ingestion import (
    ALLOWED_EXTENSIONS,
    UNSUPPORTED_LEGACY,
    document_registry,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])

def _stored_path(document_id: str) -> Path | None:
    registry_path = settings.data_dir / "documents_registry.json"
    if not registry_path.exists():
        return None
    reg = json.loads(registry_path.read_text(encoding="utf-8"))
    entry = reg.get(document_id)
    if not entry or not entry.get("stored_filename"):
        return None
    path = settings.uploads_dir / entry["stored_filename"]
    return path if path.exists() else None


@router.get("", response_model=list[DocumentInfo])
def list_documents(_user: dict | None = Depends(get_current_user)) -> list[DocumentInfo]:
    return document_registry.list_documents()


@router.get("/{document_id}", response_model=DocumentInfo)
def get_document(
    document_id: str,
    _user: dict | None = Depends(get_current_user),
) -> DocumentInfo:
    doc = document_registry.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/{document_id}/file")
def download_document_file(
    document_id: str,
    _user: dict | None = Depends(get_current_user),
) -> FileResponse:
    doc = document_registry.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    path = _stored_path(document_id)
    if not path:
        raise HTTPException(status_code=404, detail="Stored file not found")
    return FileResponse(path, filename=doc.filename)


@router.post("/upload", response_model=DocumentInfo)
async def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(None),
    category: DocumentCategory = Form(DocumentCategory.OTHER),
    department: str | None = Form(None),
    tags: str | None = Form(None),
    _user: dict | None = Depends(get_current_user),
) -> DocumentInfo:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required")

    suffix = Path(file.filename).suffix.lower()
    if suffix in UNSUPPORTED_LEGACY:
        raise HTTPException(
            status_code=400,
            detail=(
                "Legacy .doc files are not supported. Save as .docx or PDF in Word, then upload."
            ),
        )
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    stored_name = f"{uuid.uuid4()}{suffix}"
    dest = settings.uploads_dir / stored_name

    content = await file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File exceeds 50 MB limit")

    dest.write_bytes(content)

    tag_list = [t.strip() for t in (tags or "").split(",") if t.strip()]
    doc_title = title or Path(file.filename).stem

    try:
        return document_registry.ingest_file(
            file_path=dest,
            original_filename=file.filename,
            title=doc_title,
            category=category,
            department=department,
            tags=tag_list,
            stored_filename=stored_name,
        )
    except ValueError as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        dest.unlink(missing_ok=True)
        logger.exception("Document ingestion failed for %s", file.filename)
        raise HTTPException(
            status_code=500,
            detail=f"Document ingestion failed: {exc}",
        ) from exc


@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    user: dict | None = Depends(get_current_user),
) -> dict:
    role = (user or {}).get("role", "")
    if role not in ("admin", "manager") and user and user.get("sub") != "anonymous":
        pass
    if not document_registry.delete_document(document_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return {"status": "deleted", "document_id": document_id}
