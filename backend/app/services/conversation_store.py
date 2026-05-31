import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)

CONV_DIR = settings.data_dir / "conversations"


def _conv_path(conversation_id: str) -> Path:
    CONV_DIR.mkdir(parents=True, exist_ok=True)
    return CONV_DIR / f"{conversation_id}.json"


def create_conversation(title: str = "New chat") -> dict:
    conv_id = str(uuid.uuid4())
    conv = {
        "id": conv_id,
        "title": title,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "messages": [],
    }
    _conv_path(conv_id).write_text(json.dumps(conv, indent=2), encoding="utf-8")
    return conv


def get_conversation(conversation_id: str) -> dict | None:
    path = _conv_path(conversation_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def list_conversations() -> list[dict]:
    if not CONV_DIR.exists():
        return []
    convs = []
    for path in CONV_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            convs.append(
                {
                    "id": data["id"],
                    "title": data.get("title", "Chat"),
                    "updated_at": data.get("updated_at"),
                    "message_count": len(data.get("messages", [])),
                }
            )
        except Exception:
            continue
    convs.sort(key=lambda c: c.get("updated_at", ""), reverse=True)
    return convs


def append_message(
    conversation_id: str,
    role: str,
    content: str,
    meta: dict | None = None,
) -> dict:
    conv = get_conversation(conversation_id) or create_conversation()
    conv["messages"].append(
        {
            "role": role,
            "content": content,
            "meta": meta or {},
            "at": datetime.now(timezone.utc).isoformat(),
        }
    )
    conv["updated_at"] = datetime.now(timezone.utc).isoformat()
    if role == "user" and len(conv["messages"]) == 1:
        conv["title"] = content[:60] + ("…" if len(content) > 60 else "")
    _conv_path(conv["id"]).write_text(json.dumps(conv, indent=2), encoding="utf-8")
    return conv
