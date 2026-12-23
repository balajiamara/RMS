from google import genai
from google.genai import types
from django.conf import settings
from rest_appp.models import Menuu
import json
import logging
import re

logger = logging.getLogger(__name__)


def _normalize_tag(value):
    return " ".join(str(value).strip().lower().split())


def _extract_json_array(raw_text):
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    parsed = json.loads(text)
    if not isinstance(parsed, list):
        raise ValueError("AI response is not a JSON array")
    return parsed


def _build_db_fallback(matched_items, mood):
    results = []
    for item in matched_items:
        food_tags = item.food_tags if isinstance(item.food_tags, list) else []
        if food_tags:
            reason = f"Matches your {mood} mood ({', '.join(str(t) for t in food_tags)})."
        else:
            reason = f"Matches your {mood} mood from our {item.Category} menu."
        results.append({
            "DishId": item.DishId,
            "reason": reason,
        })
    return results


def _get_gemini_client():
    api_key = getattr(settings, "GEMINI_API_KEY", None)
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not configured")
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=15000),
    )


def _match_dishes(all_items, requested_moods, requested_food_tags):
    norm_moods = {_normalize_tag(m) for m in requested_moods if _normalize_tag(m)}
    norm_foods = {_normalize_tag(f) for f in requested_food_tags if _normalize_tag(f)}

    matched = []
    for item in all_items:
        raw_mood_tags = item.mood_tags if isinstance(item.mood_tags, list) else []
        raw_food_tags = item.food_tags if isinstance(item.food_tags, list) else []
        item_moods = {_normalize_tag(t) for t in raw_mood_tags}
        item_foods = {_normalize_tag(t) for t in raw_food_tags}

        mood_hit = bool(norm_moods and (norm_moods & item_moods))
        food_hit = bool(norm_foods and (norm_foods & item_foods))

        if mood_hit or (not norm_moods and food_hit):
            matched.append(item)

    return matched


def _validate_ai_results(parsed, valid_ids):
    valid_results = []
    seen = set()
    for entry in parsed:
        if not isinstance(entry, dict):
            continue
        raw_id = entry.get("DishId")
        try:
            dish_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        if dish_id not in valid_ids or dish_id in seen:
            continue
        reason = str(entry.get("reason", "")).strip()
        if not reason:
            continue
        seen.add(dish_id)
        valid_results.append({"DishId": dish_id, "reason": reason})
    return valid_results


def recommend_food_by_mood(mood, mood_tags=None, food_tags=None, craving=None):
    requested_moods = list(mood_tags) if mood_tags else []
    if not requested_moods and mood:
        requested_moods = [m.strip() for m in str(mood).split(",") if m.strip()]
    requested_food_tags = list(food_tags) if food_tags else []
    craving_text = str(craving).strip() if craving else ""

    normalized_mood = _normalize_tag(mood)
    logger.info(
        "[RECOMMEND] mood=%r (normalized=%r) mood_tags=%r food_tags=%r has_craving=%s",
        mood, normalized_mood, requested_moods, requested_food_tags, bool(craving_text),
    )

    all_items = list(Menuu.objects.all())
    print(f"[RECOMMEND] Total menu records retrieved from DB: {len(all_items)}")
    if not all_items:
        print("[RECOMMEND] No menu records found in database.")
        return []

    matched_items = _match_dishes(all_items, requested_moods, requested_food_tags)
    print(f"[RECOMMEND] Dishes matching database tag filter: {len(matched_items)}")

    # Candidate pool for Gemini: all real DB menu records so it can also honor craving/ingredients
    valid_ids = {item.DishId for item in all_items}
    menu_data = [
        {
            "DishId": i.DishId,
            "DishName": i.DishName,
            "Category": i.Category,
            "DishType": i.DishType,
            "Price": i.Price,
            "Ingredients": i.Ingredients,
            "mood_tags": i.mood_tags if isinstance(i.mood_tags, list) else [],
            "food_tags": i.food_tags if isinstance(i.food_tags, list) else [],
        }
        for i in all_items
    ]

    preferences = {
        "mood": mood,
        "mood_tags": requested_moods,
        "food_tags": requested_food_tags,
        "craving": craving_text,
    }

    prompt = f"""You are Chef AI, a warm and persuasive restaurant recommendation assistant.

STRICT RULES:
- Recommend ONLY dishes from the Menu JSON below.
- NEVER invent dishes, DishIds, prices, or ingredients.
- Prioritize dishes whose mood_tags, food_tags, ingredients, or category match the Customer Preferences.
- Pick up to 3 best-matching dishes.
- For each selected dish, write a concise, personalized, appetizing explanation (1-2 sentences) referencing its real ingredients, flavors, or tags and why it fits the customer's preferences.
- Return ONLY a valid JSON array with no markdown or extra text.

Required output format:
[
  {{ "DishId": number, "reason": string }}
]

Customer Preferences:
{json.dumps(preferences, ensure_ascii=False)}

Menu:
{json.dumps(menu_data, ensure_ascii=False)}
"""

    model_name = getattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")

    try:
        print(f"[RECOMMEND] Invoking Gemini model {model_name!r} with {len(all_items)} real DB dish(es).")
        client = _get_gemini_client()
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.4,
            ),
        )

        raw = getattr(response, "text", None) or ""
        print("[RECOMMEND] Gemini raw output received (length=%d)" % len(raw))

        parsed = _extract_json_array(raw)
        valid_results = _validate_ai_results(parsed, valid_ids)
        if valid_results:
            print(f"[RECOMMEND] Gemini returned {len(valid_results)} validated recommendation(s).")
            return valid_results

        print("[RECOMMEND] Gemini returned no valid DishIds; executing database fallback.")
        return _build_db_fallback(matched_items, mood)

    except Exception as e:
        # Log error safely without exposing API keys or request secrets
        safe_msg = str(e)
        api_key = getattr(settings, "GEMINI_API_KEY", None)
        if api_key:
            safe_msg = safe_msg.replace(api_key, "[REDACTED]")
        print(f"[RECOMMEND] GEMINI ERROR ({type(e).__name__}): {safe_msg}")
        logger.warning(
            "Gemini recommendation failed (%s); falling back to database matching.",
            type(e).__name__,
        )
        return _build_db_fallback(matched_items, mood)
