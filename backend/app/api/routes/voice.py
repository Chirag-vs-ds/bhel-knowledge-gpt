import logging
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from openai import OpenAI

from app.auth import get_current_user
from app.config import settings
from app.models.schemas import TranscribeResponse
from app.services.language_service import detect_language

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe_audio(
    audio: UploadFile = File(...),
    _user: dict | None = Depends(get_current_user),
) -> TranscribeResponse:
    if not audio.filename:
        raise HTTPException(status_code=400, detail="Audio file required")

    suffix = Path(audio.filename).suffix.lower() or ".webm"
    content = await audio.read()
    if len(content) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio exceeds 25 MB")

    start = time.time()
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        text = _transcribe_file(Path(tmp_path))
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    if not text.strip():
        raise HTTPException(status_code=422, detail="Could not transcribe audio")

    detected = detect_language(text)
    logger.info("Voice transcribed (%s): %r", detected, text[:100])
    return TranscribeResponse(
        text=text.strip(),
        detected_language=detected,
        duration_seconds=round(time.time() - start, 2),
    )


def _transcribe_file(path: Path) -> str:
    if settings.openai_api_key:
        client = OpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)
        with open(path, "rb") as f:
            result = client.audio.transcriptions.create(
                model="whisper-1",
                file=f,
                language=None,
            )
        return result.text or ""

    if settings.gemini_api_key:
        return _transcribe_with_gemini(path)

    raise HTTPException(
        status_code=503,
        detail="Voice transcription requires OPENAI_API_KEY (Whisper) or GEMINI_API_KEY. "
        "Alternatively use browser speech recognition in the UI.",
    )


def _transcribe_with_gemini(path: Path) -> str:
    import google.generativeai as genai

    genai.configure(api_key=settings.gemini_api_key)
    uploaded = genai.upload_file(str(path))
    model = genai.GenerativeModel(settings.gemini_model)
    response = model.generate_content(
        [
            uploaded,
            "Transcribe this audio exactly. Support English and Hinglish (Hindi in Latin script). "
            "Return only the transcription text.",
        ]
    )
    return (response.text or "").strip()
