# # from openai import OpenAI
# # from django.conf import settings
# # from rest_appp.models import Menuu   # change app name if needed

# # client = OpenAI(api_key=settings.OPENAI_API_KEY)


# # def recommend_food_by_mood(mood):
# #     # 1️⃣ Get menu items that match the mood
# #     items = Menuu.objects.filter(mood_tags__contains=[mood])

# #     if not items.exists():
# #         return []

# #     # 2️⃣ Prepare menu for AI
# #     menu_data = []
# #     for item in items:
# #         menu_data.append({
# #             "DishId": item.DishId,
# #             "DishName": item.DishName,
# #             "Category": item.Category,
# #             "food_tags": item.food_tags,
# #             "Price": item.Price
# #         })

# #     # 3️⃣ AI prompt
# #     prompt = f"""
# # You are an AI food recommendation assistant.

# # RULES:
# # - Recommend ONLY from the menu list below
# # - Do NOT invent items
# # - Suggest maximum 3 dishes
# # - Give short reasons

# # User mood: {mood}

# # Menu:
# # {menu_data}
# # """

# #     # 4️⃣ Call OpenAI
# #     response = client.chat.completions.create(
# #         model="gpt-4o-mini",
# #         messages=[
# #             {"role": "user", "content": prompt}
# #         ]
# #     )

# #     # 5️⃣ Return AI response text
# #     return response.choices[0].message.content



# # from openai import OpenAI
# # from django.conf import settings
# # from rest_appp.models import Menuu
# # import json

# # client = OpenAI(api_key=settings.OPENAI_API_KEY)


# # def recommend_food_by_mood(mood):
# #     # 1️⃣ Get menu items that match the mood
# #     items = Menuu.objects.filter(mood_tags__contains=[mood])

# #     if not items.exists():
# #         return []

# #     # 2️⃣ Prepare minimal menu data for AI
# #     menu_data = []
# #     for item in items:
# #         menu_data.append({
# #             "DishId": item.DishId,
# #             "DishName": item.DishName,
# #             "food_tags": item.food_tags,
# #             "Category": item.Category
# #         })

# #     # 3️⃣ AI prompt (STRICT JSON OUTPUT)
# #     prompt = f"""
# # You are an AI food recommendation assistant.

# # RULES:
# # - Choose ONLY from the menu list below
# # - Do NOT invent items
# # - Return ONLY valid JSON
# # - Select maximum 3 dishes

# # User mood: {mood}

# # Menu:
# # {menu_data}

# # Return format:
# # {{
# #   "recommended_dish_ids": [1, 2, 3]
# # }}
# # """

# #     response = client.chat.completions.create(
# #         model="gpt-4o-mini",
# #         messages=[{"role": "user", "content": prompt}]
# #     )

# #     # 4️⃣ Parse AI response safely
# #     ai_text = response.choices[0].message.content

# #     try:
# #         ai_json = json.loads(ai_text)
# #         return ai_json.get("recommended_dish_ids", [])
# #     except Exception:
# #         return []



# # from openai import OpenAI
# # from django.conf import settings
# # from rest_appp.models import Menuu
# # import json

# # client = OpenAI(api_key=settings.OPENAI_API_KEY)


# # def recommend_food_by_mood(mood):
# #     items = Menuu.objects.filter(mood_tags__contains=[mood])

# #     if not items.exists():
# #         return []

# #     menu_data = []
# #     for item in items:
# #         menu_data.append({
# #             "DishId": item.DishId,
# #             "DishName": item.DishName,
# #             "food_tags": item.food_tags,
# #             "Category": item.Category
# #         })

# #     prompt = f"""
# # You are a food recommendation assistant.

# # Return ONLY valid JSON.
# # Pick maximum 3 dishes.

# # Format:
# # [
# #   {{ "DishId": number, "reason": string }}
# # ]

# # User mood: {mood}

# # Menu:
# # {menu_data}
# # """

# #     response = client.chat.completions.create(
# #         model="gpt-4o-mini",
# #         messages=[{"role": "user", "content": prompt}],
# #         temperature=0.2
# #     )

# #     try:
# #         return json.loads(response.choices[0].message.content)
# #     except Exception:
# #         return []


# # services.py
# from openai import OpenAI
# from django.conf import settings
# from rest_appp.models import Menuu

# client = OpenAI(api_key=settings.OPENAI_API_KEY)

# def recommend_food_by_mood(mood):
#     mood = mood.strip().lower()

#     # ✅ correct JSON filter
#     items = Menuu.objects.filter(mood_tags__contains=[mood])
#     if not items.exists():
#         print("NO ITEMS FOUND IN DB")
#         return []

#     menu_data = [
#         {
#             "DishId": i.DishId,
#             "DishName": i.DishName,
#             "Category": i.Category
#         }
#         for i in items
#     ]

#     prompt = f"""
# Return ONLY a JSON ARRAY.

# [
#   {{ "DishId": number, "reason": string }}
# ]

# Pick maximum 3 dishes.

# Mood: {mood}
# Menu: {menu_data}
# """

#     try:
#         response = client.responses.create(
#             model="gpt-4.1-mini",
#             input=prompt,
#             response_format={"type": "json_array"}
#         )

#         print("AI OUTPUT:", response.output_parsed)
#         return response.output_parsed

#     except Exception as e:
#         print("OPENAI ERROR:", e)
#         return []



from openai import OpenAI
from django.conf import settings
from rest_appp.models import Menuu
import json
import logging
import re

logger = logging.getLogger(__name__)
client = OpenAI(api_key=settings.OPENAI_API_KEY)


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


def recommend_food_by_mood(mood):
    normalized_mood = _normalize_tag(mood)
    print(f"[RECOMMEND] Requested mood={mood!r} (normalized={normalized_mood!r})")

    all_items = list(Menuu.objects.all())
    print(f"[RECOMMEND] Total menu records retrieved from DB: {len(all_items)}")

    matched_items = []
    for item in all_items:
        raw_mood_tags = item.mood_tags if isinstance(item.mood_tags, list) else []
        raw_food_tags = item.food_tags if isinstance(item.food_tags, list) else []
        print(
            f"[RECOMMEND] DishId={item.DishId} DishName={item.DishName!r} "
            f"mood_tags={raw_mood_tags!r} food_tags={raw_food_tags!r}"
        )
        normalized_tags = [_normalize_tag(tag) for tag in raw_mood_tags]
        if normalized_mood in normalized_tags:
            matched_items.append(item)

    print(f"[RECOMMEND] Dishes remaining after mood filter: {len(matched_items)}")
    if not matched_items:
        print("[RECOMMEND] AI model NOT invoked because 0 dishes matched the mood.")
        return []

    valid_ids = {item.DishId for item in matched_items}
    menu_data = [
        {
            "DishId": i.DishId,
            "DishName": i.DishName,
            "Category": i.Category,
            "mood_tags": i.mood_tags if isinstance(i.mood_tags, list) else [],
            "food_tags": i.food_tags if isinstance(i.food_tags, list) else [],
        }
        for i in matched_items
    ]

    prompt = f"""
Return ONLY a valid JSON ARRAY.
No explanation outside JSON. No extra text.

For EACH dish in the Menu, generate a short friendly reason
explaining why it matches the given mood.

Format:
[
  {{ "DishId": number, "reason": string }}
]

Mood: {mood}

Menu:
{json.dumps(menu_data)}
"""

    try:
        print(f"[RECOMMEND] Invoking AI model 'gpt-4o-mini' for {len(matched_items)} matched dish(es).")
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
        )

        raw = response.choices[0].message.content
        print("[RECOMMEND] AI raw output:", raw)

        parsed = _extract_json_array(raw)
        valid_results = [
            {"DishId": entry["DishId"], "reason": str(entry.get("reason", ""))}
            for entry in parsed
            if isinstance(entry, dict) and entry.get("DishId") in valid_ids
        ]
        if valid_results:
            return valid_results

        print("[RECOMMEND] AI returned no valid DishIds matching DB results; falling back to matched DB dishes.")
        return _build_db_fallback(matched_items, mood)

    except Exception as e:
        print(f"[RECOMMEND] OPENAI ERROR ({type(e).__name__}): {e}")
        logger.exception("OpenAI recommendation call failed for mood=%r", mood)
        # Do not silently drop real matched dishes from Supabase when AI is unavailable
        return _build_db_fallback(matched_items, mood)
