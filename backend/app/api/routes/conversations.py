from fastapi import APIRouter, Depends, HTTPException

from app.auth import get_current_user
from app.models.schemas import ConversationSummary
from app.services.conversation_store import create_conversation, get_conversation, list_conversations

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationSummary])
def list_all(_user: dict | None = Depends(get_current_user)) -> list[ConversationSummary]:
    return [ConversationSummary(**c) for c in list_conversations()]


@router.post("", response_model=ConversationSummary)
def create_new(_user: dict | None = Depends(get_current_user)) -> ConversationSummary:
    conv = create_conversation()
    return ConversationSummary(
        id=conv["id"],
        title=conv["title"],
        updated_at=conv["updated_at"],
        message_count=0,
    )


@router.get("/{conversation_id}")
def get_one(
    conversation_id: str,
    _user: dict | None = Depends(get_current_user),
) -> dict:
    conv = get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv
