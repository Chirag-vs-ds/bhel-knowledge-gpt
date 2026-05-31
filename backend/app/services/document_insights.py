import json
import logging
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)

INSIGHTS_FILE = settings.data_dir / "document_insights.json"


def _load() -> dict:
    if not INSIGHTS_FILE.exists():
        return {}
    with open(INSIGHTS_FILE, encoding="utf-8") as f:
        return json.load(f)


def _save(data: dict) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    with open(INSIGHTS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def generate_insights(document_id: str, title: str, sample_chunks: list[str]) -> dict:
    sample = "\n\n".join(sample_chunks[:5])[:4000]
    suggested_questions = [
        "What is the acceptable vibration level?",
        "Explain emergency shutdown procedure.",
        "Summarize weekly maintenance activities.",
        "What safety precautions should be followed?",
    ]
    key_topics = ["Maintenance", "Safety", "Inspection", "Operations"]
    key_takeaways = ["Refer to uploaded document for plant-specific limits and procedures."]

    if settings.gemini_api_key and sample.strip():
        try:
            import google.generativeai as genai

            genai.configure(api_key=settings.gemini_api_key)
            model = genai.GenerativeModel(settings.gemini_model)
            prompt = (
                f"Document title: {title}\n\nExcerpt:\n{sample}\n\n"
                "Return JSON only with keys: suggested_questions (array of 5 strings, "
                "mix English and Hinglish), key_topics (array of 4 strings), "
                "key_takeaways (array of 3 short strings). Industrial BHEL context."
            )
            response = model.generate_content(prompt, generation_config={"temperature": 0.2})
            text = (response.text or "").strip()
            if "```" in text:
                text = text.split("```")[1].replace("json", "").strip()
            parsed = json.loads(text)
            suggested_questions = parsed.get("suggested_questions", suggested_questions)
            key_topics = parsed.get("key_topics", key_topics)
            key_takeaways = parsed.get("key_takeaways", key_takeaways)
        except Exception as exc:
            logger.warning("Insight generation failed for %s: %s", document_id, exc)

    insights = {
        "document_id": document_id,
        "title": title,
        "suggested_questions": suggested_questions[:6],
        "key_topics": key_topics[:6],
        "key_takeaways": key_takeaways[:5],
    }
    data = _load()
    data[document_id] = insights
    _save(data)
    logger.info("Generated insights for document %s", document_id)
    return insights


def get_insights(document_id: str) -> dict | None:
    return _load().get(document_id)


def get_all_insights() -> list[dict]:
    return list(_load().values())
