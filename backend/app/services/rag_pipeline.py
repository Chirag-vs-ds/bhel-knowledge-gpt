import logging
import uuid
from typing import Generator

from app.config import settings
from app.models.schemas import Citation, DocumentCategory
from app.services.language_service import format_answer_hinglish, resolve_languages
from app.services.rag import (
    SYSTEM_PROMPT,
    _build_context,
    _fallback_answer,
    _generate_gemini,
    _generate_ollama,
    _generate_openai,
    _hits_to_citations,
    _llm_available,
)
from app.services.retrieval import rerank_hits
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)


def _retrieve(message_en: str, document_ids, category):
    store = get_vector_store()
    raw_hits = store.search(
        query=message_en,
        top_k=settings.retrieval_top_k,
        document_ids=document_ids,
        category=category.value if category else None,
    )
    hits = rerank_hits(message_en, raw_hits, settings.retrieval_top_k)
    relevant = [h for h in hits if h["relevance_score"] >= settings.min_relevance_score]
    context_hits = [
        h
        for h in (relevant or hits)
        if str((h.get("metadata") or {}).get("is_reference", "false")).lower() != "true"
    ] or (relevant or hits)[:1]
    return hits, relevant, context_hits


def _generate_answer(user_message_en: str, context: str) -> tuple[str, str]:
    if settings.gemini_api_key:
        return _generate_gemini(user_message_en, context)
    if settings.openai_api_key:
        return _generate_openai(user_message_en, context)
    if _llm_available():
        return _generate_ollama(user_message_en, context)
    return "", "none"


class RAGPipeline:
    def run(
        self,
        message: str,
        language_preference: str = "auto",
        document_ids: list[str] | None = None,
        category: DocumentCategory | None = None,
        conversation_id: str | None = None,
    ) -> dict:
        conv_id = conversation_id or str(uuid.uuid4())
        detected, response_lang, search_query = resolve_languages(message, language_preference)

        hits, relevant_hits, context_hits = _retrieve(
            search_query, document_ids, category
        )

        for i, hit in enumerate(context_hits[: settings.retrieval_top_k], start=1):
            meta = hit.get("metadata") or {}
            logger.info(
                "Retrieved #%d page=%s section=%r | %s",
                i,
                meta.get("page"),
                meta.get("section"),
                hit.get("text", "")[:200].replace("\n", " "),
            )

        citations = _hits_to_citations(context_hits[: settings.retrieval_top_k])
        grounded = len(relevant_hits) > 0

        if not grounded:
            no_answer_en = (
                "No matching content was found in the knowledge base for this question. "
                "Upload the relevant document or narrow your search."
            )
            final = (
                format_answer_hinglish(no_answer_en, message)
                if response_lang == "hinglish"
                else no_answer_en
            )
            return self._result(
                conv_id, message, detected, response_lang, search_query,
                final, final, citations, False, "none",
            )

        context = _build_context(context_hits[: settings.retrieval_top_k])
        try:
            answer_en, model_used = _generate_answer(search_query, context)
            if not answer_en:
                answer_en, model_used = _fallback_answer(context_hits, search_query)[0]
        except Exception as exc:
            logger.exception("LLM generation failed: %s", exc)
            answer_en, model_used = _fallback_answer(context_hits, search_query)

        if response_lang == "hinglish":
            final_answer = format_answer_hinglish(answer_en, message)
        else:
            final_answer = answer_en

        return self._result(
            conv_id, message, detected, response_lang, search_query,
            final_answer, answer_en, citations, True, model_used,
        )

    def stream(
        self,
        message: str,
        language_preference: str = "auto",
        document_ids: list[str] | None = None,
        category: DocumentCategory | None = None,
        conversation_id: str | None = None,
    ) -> Generator[str, None, None]:
        result = self.run(
            message, language_preference, document_ids, category, conversation_id
        )
        text = result["answer"]
        chunk_size = 24
        for i in range(0, len(text), chunk_size):
            yield text[i : i + chunk_size]

    def _result(
        self,
        conv_id,
        original,
        detected,
        response_lang,
        search_query,
        answer,
        answer_en,
        citations,
        grounded,
        model_used,
    ) -> dict:
        return {
            "answer": answer,
            "answer_english": answer_en,
            "citations": citations,
            "conversation_id": conv_id,
            "grounded": grounded,
            "model_used": model_used,
            "original_query": original,
            "detected_language": detected,
            "response_language": response_lang,
            "search_query": search_query,
        }


rag_pipeline = RAGPipeline()
