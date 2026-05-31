import json
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.auth import get_current_user
from app.models.schemas import ChatRequest, ChatResponse
from app.services.analytics_store import record_query
from app.services.conversation_store import append_message
from app.services.rag_pipeline import rag_pipeline

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


def _to_response(result: dict) -> ChatResponse:
    return ChatResponse(
        answer=result["answer"],
        citations=result["citations"],
        conversation_id=result["conversation_id"],
        grounded=result["grounded"],
        model_used=result["model_used"],
        original_query=result["original_query"],
        detected_language=result["detected_language"],
        response_language=result["response_language"],
        search_query=result["search_query"],
        answer_english=result.get("answer_english"),
    )


@router.post("", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    _user: dict | None = Depends(get_current_user),
) -> ChatResponse:
    result = rag_pipeline.run(
        message=request.message,
        language_preference=request.language.value,
        document_ids=request.document_ids,
        category=request.category,
        conversation_id=request.conversation_id,
    )

    record_query(
        question=request.message,
        detected_language=result["detected_language"],
        input_mode=request.input_mode,
        document_ids=request.document_ids,
    )

    conv_id = result["conversation_id"]
    append_message(conv_id, "user", request.message, {"language": result["detected_language"]})
    append_message(
        conv_id,
        "assistant",
        result["answer"],
        {
            "citations": [
                c.model_dump() if hasattr(c, "model_dump") else c
                for c in result["citations"]
            ],
            "search_query": result["search_query"],
            "response_language": result["response_language"],
        },
    )

    logger.info(
        "Chat complete | lang=%s→%s | search=%r",
        result["detected_language"],
        result["response_language"],
        result["search_query"][:80],
    )
    return _to_response(result)


@router.post("/stream")
def chat_stream(
    request: ChatRequest,
    _user: dict | None = Depends(get_current_user),
):
    result = rag_pipeline.run(
        message=request.message,
        language_preference=request.language.value,
        document_ids=request.document_ids,
        category=request.category,
        conversation_id=request.conversation_id,
    )

    record_query(
        question=request.message,
        detected_language=result["detected_language"],
        input_mode=request.input_mode,
        document_ids=request.document_ids,
    )

    conv_id = result["conversation_id"]
    append_message(conv_id, "user", request.message, {"language": result["detected_language"]})

    def event_generator():
        meta = {
            "type": "meta",
            "conversation_id": conv_id,
            "detected_language": result["detected_language"],
            "response_language": result["response_language"],
            "search_query": result["search_query"],
            "citations": [
                c.model_dump() if hasattr(c, "model_dump") else c
                for c in result["citations"]
            ],
            "grounded": result["grounded"],
            "model_used": result["model_used"],
        }
        yield f"data: {json.dumps(meta)}\n\n"
        text = result["answer"]
        chunk_size = 20
        for i in range(0, len(text), chunk_size):
            yield f"data: {json.dumps({'type': 'token', 'content': text[i:i+chunk_size]})}\n\n"
        yield f"data: {json.dumps({'type': 'done'})}\n\n"
        append_message(conv_id, "assistant", text, meta)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
