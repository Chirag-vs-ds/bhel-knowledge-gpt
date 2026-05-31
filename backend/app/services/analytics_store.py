import json
import logging
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)

ANALYTICS_FILE = settings.data_dir / "analytics.json"


def _load() -> dict:
    if not ANALYTICS_FILE.exists():
        return {
            "total_text_queries": 0,
            "total_voice_queries": 0,
            "english_queries": 0,
            "hinglish_queries": 0,
            "questions": [],
            "document_access": [],
        }
    with open(ANALYTICS_FILE, encoding="utf-8") as f:
        return json.load(f)


def _save(data: dict) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    with open(ANALYTICS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def record_query(
    *,
    question: str,
    detected_language: str,
    input_mode: str,
    document_ids: list[str] | None = None,
) -> None:
    data = _load()
    if input_mode == "voice":
        data["total_voice_queries"] += 1
    else:
        data["total_text_queries"] += 1
    if detected_language == "hinglish":
        data["hinglish_queries"] += 1
    else:
        data["english_queries"] += 1
    data["questions"].append(
        {
            "question": question[:500],
            "language": detected_language,
            "mode": input_mode,
            "at": datetime.now(timezone.utc).isoformat(),
        }
    )
    data["questions"] = data["questions"][-500:]
    for doc_id in document_ids or []:
        data["document_access"].append(
            {"document_id": doc_id, "at": datetime.now(timezone.utc).isoformat()}
        )
    data["document_access"] = data["document_access"][-1000:]
    _save(data)
    logger.info("Analytics recorded: %s %s query", detected_language, input_mode)


def get_dashboard() -> dict:
    data = _load()
    q_counter = Counter(q["question"].lower().strip() for q in data["questions"])
    doc_counter = Counter(d["document_id"] for d in data["document_access"])
    return {
        "total_text_queries": data["total_text_queries"],
        "total_voice_queries": data["total_voice_queries"],
        "english_queries": data["english_queries"],
        "hinglish_queries": data["hinglish_queries"],
        "total_queries": data["total_text_queries"] + data["total_voice_queries"],
        "most_asked_questions": [
            {"question": q, "count": c} for q, c in q_counter.most_common(10)
        ],
        "most_accessed_documents": [
            {"document_id": d, "count": c} for d, c in doc_counter.most_common(10)
        ],
        "recent_questions": data["questions"][-20:],
    }
