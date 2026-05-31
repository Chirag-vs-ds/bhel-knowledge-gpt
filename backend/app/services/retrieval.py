import logging
import re

logger = logging.getLogger(__name__)

REFERENCE_SECTION_MARKERS = (
    "sample question",
    "testing rag",
    "for testing",
    "example question",
    "test rag",
    "faq",
)

ANSWER_PATTERNS = (
    re.compile(r"vibration\s+level\s*:", re.I),
    re.compile(r"less\s+than\s+\d", re.I),
    re.compile(r"\d+(?:\.\d+)?\s*mm/s", re.I),
    re.compile(r"acceptable\s+.*\d", re.I),
)


def is_reference_section(section: str, text: str) -> bool:
    combined = f"{section} {text[:300]}".lower()
    return any(marker in combined for marker in REFERENCE_SECTION_MARKERS)


def split_text_by_sections(text: str) -> list[tuple[str, str]]:
    """Split page text into (section_title, section_body) pairs."""
    header_pattern = re.compile(
        r"(?:^|\n)"
        r"([A-Z][A-Za-z0-9 \-/&]{3,60}"
        r"(?:Checklist|SOP|Procedure|Guide|Questions|Section|Inspection|Maintenance|Policy|Manual)?"
        r"[A-Za-z0-9 \-/&]*)"
        r"\s*(?=\n|$)",
        re.MULTILINE,
    )
    matches = list(header_pattern.finditer(text))
    if not matches:
        return [("Document", text)]

    sections: list[tuple[str, str]] = []
    for i, match in enumerate(matches):
        title = match.group(1).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body or title:
            sections.append((title, body or title))
    return sections or [("Document", text)]


def rerank_hits(query: str, hits: list[dict], top_k: int) -> list[dict]:
    """Re-score vector hits to prefer factual answer chunks over question-echo chunks."""
    query_norm = re.sub(r"\s+", " ", query.lower().strip(" ?"))

    rescored: list[dict] = []
    for hit in hits:
        text = hit.get("text", "")
        meta = hit.get("metadata") or {}
        score = float(hit.get("relevance_score", 0.0))

        section = str(meta.get("section", ""))
        is_ref = str(meta.get("is_reference", "false")).lower() == "true"
        if is_ref or is_reference_section(section, text):
            score -= 0.35
            logger.debug("Rerank penalty (reference section): chunk %s", meta.get("chunk_index"))

        text_lower = text.lower()
        if query_norm in text_lower:
            has_answer_signal = any(p.search(text) for p in ANSWER_PATTERNS)
            if not has_answer_signal:
                score -= 0.40
                logger.debug("Rerank penalty (question echo): chunk %s", meta.get("chunk_index"))

        question_marks = text.count("?")
        if question_marks >= 1 and not any(p.search(text) for p in ANSWER_PATTERNS):
            score -= 0.12 * question_marks

        for pattern in ANSWER_PATTERNS:
            if pattern.search(text):
                score += 0.22

        query_terms = [t for t in re.findall(r"[a-z0-9]+", query_norm) if len(t) > 3]
        if query_terms:
            overlap = sum(1 for t in query_terms if t in text_lower) / len(query_terms)
            score += overlap * 0.08

        if "checklist" in section.lower() or "inspection" in section.lower():
            score += 0.10

        hit_copy = dict(hit)
        hit_copy["rerank_score"] = round(score, 4)
        hit_copy["relevance_score"] = round(max(0.0, min(1.0, score)), 4)
        rescored.append(hit_copy)

    rescored.sort(key=lambda h: h["rerank_score"], reverse=True)
    final = rescored[:top_k]

    logger.info("Reranked top-%d retrieval results:", len(final))
    for i, hit in enumerate(final, start=1):
        meta = hit.get("metadata") or {}
        preview = hit.get("text", "")[:120].replace("\n", " ")
        logger.info(
            "  #%d score=%.4f page=%s section=%r | %s…",
            i,
            hit["rerank_score"],
            meta.get("page", "N/A"),
            meta.get("section", ""),
            preview,
        )

    return final
