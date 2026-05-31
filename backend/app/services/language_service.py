import logging
import re

from app.config import settings

logger = logging.getLogger(__name__)

HINGLISH_MARKERS = (
    "kya", "ka", "ke", "ki", "ko", "me", "mein", "hai", "hain", "ho", "hota", "hoti",
    "karna", "karne", "karo", "batao", "bata", "kitna", "kitni", "kaise", "kyun",
    "aur", "ya", "se", "par", "pe", "ke liye", "chahiye", "hona", "hogi", "nahi",
    "mat", "simple", "words", "explain", "procedure", "check", "karna hota",
)

TECHNICAL_TERMS = (
    "turbine", "bearing", "vibration", "rotor", "maintenance", "shutdown",
    "pressure", "temperature", "inspection", "sop", "manual", "bhel", "mm/s",
    "bar", "pump", "steam", "alignment", "filter", "sensor", "valve",
)


def detect_language(text: str) -> str:
    """Return 'hinglish' or 'english'."""
    lower = text.lower()
    marker_hits = sum(1 for m in HINGLISH_MARKERS if re.search(rf"\b{re.escape(m)}\b", lower))
    devanagari = len(re.findall(r"[\u0900-\u097F]", text))
    if devanagari >= 2:
        return "hinglish"
    if marker_hits >= 2:
        return "hinglish"
    if marker_hits == 1 and any(w in lower for w in ("ka", "ki", "ke", "ko", "me", "hai")):
        return "hinglish"
    return "english"


def resolve_languages(
    query: str,
    preference: str,
) -> tuple[str, str, str]:
    """
    Returns (detected_language, response_language, english_search_query).
    """
    detected = detect_language(query)
    if preference == "english":
        response_lang = "english"
    elif preference == "hinglish":
        response_lang = "hinglish"
    else:
        response_lang = detected

    if detected == "hinglish" or preference == "hinglish":
        english_query = translate_to_english(query)
    else:
        english_query = query

    logger.info(
        "Language | original=%r detected=%s preference=%s response=%s search=%r",
        query[:80],
        detected,
        preference,
        response_lang,
        english_query[:80],
    )
    return detected, response_lang, english_query


def _gemini_text(prompt: str, system: str) -> str:
    import google.generativeai as genai

    if not settings.gemini_api_key:
        return ""
    genai.configure(api_key=settings.gemini_api_key)
    model = genai.GenerativeModel(
        model_name=settings.gemini_model,
        system_instruction=system,
    )
    response = model.generate_content(prompt, generation_config={"temperature": 0.1})
    return (response.text or "").strip()


def translate_to_english(hinglish_query: str) -> str:
    system = (
        "You translate Hinglish (Hindi written in Latin script) industrial questions to English. "
        "Keep technical terms in English: Turbine, Bearing, Vibration, Rotor, Maintenance, etc. "
        "Return ONLY the English question, no explanation."
    )
    result = _gemini_text(f"Translate to English:\n{hinglish_query}", system)
    if result:
        return result
    return hinglish_query


def format_answer_hinglish(english_answer: str, original_query: str) -> str:
    terms = ", ".join(t.title() for t in TECHNICAL_TERMS[:20])
    system = (
        "You convert technical answers into natural Hinglish for BHEL plant staff. "
        f"NEVER translate these technical terms — keep in English: {terms}. "
        "Use simple industrial language. Start naturally e.g. 'Document ke according...'. "
        "Do not be overly literal. Return ONLY the Hinglish answer."
    )
    prompt = (
        f"User question (Hinglish): {original_query}\n\n"
        f"English answer from documents:\n{english_answer}\n\n"
        "Write the Hinglish response:"
    )
    result = _gemini_text(prompt, system)
    if result:
        return result
    return f"Document ke according, {english_answer}"
