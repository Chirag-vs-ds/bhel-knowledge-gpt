import logging
import uuid

import httpx
from openai import OpenAI

from app.config import settings
from app.models.schemas import ChatResponse, Citation, DocumentCategory
from app.services.retrieval import rerank_hits
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)
SYSTEM_PROMPT = """You are the BHEL Enterprise Knowledge Management Assistant.
You answer questions ONLY using the provided context excerpts from organizational documents
(SOPs, manuals, policies, reports, maintenance guides, training materials).

Rules:
1. If the context does not contain enough information, say clearly that the answer is not found in the uploaded documents. Do not invent procedures, specifications, or policies.
2. Be precise, technical, and concise. Use bullet points for steps or checklists when appropriate.
3. When citing information, reference the source document title and page when available.
4. Never use general world knowledge to fill gaps when organizational context is missing.
5. Prefer safety-critical wording from source documents verbatim when discussing procedures or hazards."""


def _build_context(hits: list[dict]) -> str:
    blocks: list[str] = []
    for i, hit in enumerate(hits, start=1):
        meta = hit.get("metadata") or {}
        title = meta.get("title", "Unknown")
        page = meta.get("page")
        page_str = f"Page {page}" if page else "Page N/A"
        blocks.append(
            f"[Source {i}] Document: {title} | {page_str} | Relevance: {hit['relevance_score']}\n"
            f"{hit['text']}"
        )
    return "\n\n---\n\n".join(blocks)


def _hits_to_citations(hits: list[dict]) -> list[Citation]:
    citations: list[Citation] = []
    seen: set[tuple] = set()

    for hit in hits:
        meta = hit.get("metadata") or {}
        doc_id = meta.get("document_id", "")
        chunk_index = int(meta.get("chunk_index", 0))
        key = (doc_id, chunk_index)
        if key in seen:
            continue
        seen.add(key)

        excerpt = hit["text"][:400] + ("..." if len(hit["text"]) > 400 else "")
        citations.append(
            Citation(
                document_id=doc_id,
                document_title=meta.get("title", "Unknown"),
                filename=meta.get("filename", ""),
                page=int(meta["page"]) if meta.get("page") is not None else None,
                chunk_index=chunk_index,
                excerpt=excerpt,
                relevance_score=hit["relevance_score"],
            )
        )
    return citations


def _llm_available() -> bool:
    if settings.gemini_api_key or settings.openai_api_key:
        return True
    try:
        with httpx.Client(timeout=2.0) as client:
            r = client.get(f"{settings.ollama_base_url}/api/tags")
            return r.status_code == 200
    except Exception:
        return False


def _generate_gemini(user_message: str, context: str) -> tuple[str, str]:
    import google.generativeai as genai

    genai.configure(api_key=settings.gemini_api_key)
    model = genai.GenerativeModel(
        model_name=settings.gemini_model,
        system_instruction=SYSTEM_PROMPT,
    )
    prompt = (
        f"Context from BHEL documents:\n\n{context}\n\n"
        f"User question: {user_message}"
    )
    response = model.generate_content(
        prompt,
        generation_config={"temperature": 0.1},
    )
    answer = response.text or ""
    return answer.strip(), f"gemini/{settings.gemini_model}"


def _generate_openai(user_message: str, context: str) -> tuple[str, str]:
    client = OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
    )
    response = client.chat.completions.create(
        model=settings.openai_model,
        temperature=0.1,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Context from BHEL documents:\n\n{context}\n\n"
                    f"User question: {user_message}"
                ),
            },
        ],
    )
    answer = response.choices[0].message.content or ""
    return answer.strip(), settings.openai_model


def _generate_ollama(user_message: str, context: str) -> tuple[str, str]:
    payload = {
        "model": settings.ollama_model,
        "stream": False,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Context from BHEL documents:\n\n{context}\n\n"
                    f"User question: {user_message}"
                ),
            },
        ],
        "options": {"temperature": 0.1},
    }
    with httpx.Client(timeout=120.0) as client:
        r = client.post(f"{settings.ollama_base_url}/api/chat", json=payload)
        r.raise_for_status()
        data = r.json()
    answer = data.get("message", {}).get("content", "")
    return answer.strip(), f"ollama/{settings.ollama_model}"


def _fallback_answer(hits: list[dict], user_message: str) -> tuple[str, str]:
    if not hits:
        return (
            "I could not find relevant information in the uploaded organizational documents "
            "for your question. Please upload the relevant SOP, manual, or policy, or rephrase your query.",
            "retrieval-only",
        )

    lines = [
        "Based on the uploaded documents (LLM unavailable — showing retrieved excerpts):",
        "",
    ]
    for i, hit in enumerate(hits[:3], start=1):
        meta = hit.get("metadata") or {}
        page = meta.get("page")
        page_str = f", page {page}" if page else ""
        lines.append(f"**{i}. {meta.get('title', 'Document')}{page_str}**")
        lines.append(hit["text"][:600])
        lines.append("")

    lines.append(
        "_Configure GEMINI_API_KEY, OPENAI_API_KEY, or run Ollama for synthesized answers._"
    )
    return "\n".join(lines), "retrieval-only"


class RAGService:
    def chat(
        self,
        message: str,
        document_ids: list[str] | None = None,
        category: DocumentCategory | None = None,
        conversation_id: str | None = None,
    ) -> ChatResponse:
        store = get_vector_store()
        raw_hits = store.search(
            query=message,
            top_k=settings.retrieval_top_k,
            document_ids=document_ids,
            category=category.value if category else None,
        )
        hits = rerank_hits(message, raw_hits, settings.retrieval_top_k)
        relevant_hits = [
            h for h in hits if h["relevance_score"] >= settings.min_relevance_score
        ]
        context_hits = [
            h
            for h in (relevant_hits or hits)
            if str((h.get("metadata") or {}).get("is_reference", "false")).lower() != "true"
        ] or (relevant_hits or hits)[:1]

        logger.info("Retrieved %d chunk(s) before LLM (after rerank):", len(context_hits))
        for i, hit in enumerate(context_hits[: settings.retrieval_top_k], start=1):
            meta = hit.get("metadata") or {}
            logger.info(
                "  LLM context #%d | page=%s | section=%r | score=%.4f\n    %s",
                i,
                meta.get("page", "N/A"),
                meta.get("section", ""),
                hit.get("rerank_score", hit["relevance_score"]),
                hit.get("text", "")[:300].replace("\n", " "),
            )

        citations = _hits_to_citations(context_hits[: settings.retrieval_top_k])
        grounded = len(relevant_hits) > 0

        if not grounded:
            return ChatResponse(
                answer=(
                    "No matching content was found in the knowledge base for this question. "
                    "Upload the relevant document or narrow your search using document filters."
                ),
                citations=[],
                conversation_id=conversation_id or str(uuid.uuid4()),
                grounded=False,
                model_used="none",
            )

        context = _build_context(context_hits[: settings.retrieval_top_k])
        model_used = "none"

        try:
            if settings.gemini_api_key:
                answer, model_used = _generate_gemini(message, context)
            elif settings.openai_api_key:
                answer, model_used = _generate_openai(message, context)
            elif _llm_available():
                answer, model_used = _generate_ollama(message, context)
            else:
                answer, model_used = _fallback_answer(context_hits, message)
        except Exception:
            answer, model_used = _fallback_answer(context_hits, message)

        return ChatResponse(
            answer=answer,
            citations=citations,
            conversation_id=conversation_id or str(uuid.uuid4()),
            grounded=True,
            model_used=model_used,
        )


rag_service = RAGService()
