"""Gemini nutrition lookup used as the first, explicitly estimated source.

Gemini is asked for a strict per-100-gram record.  The provider accepts only
finite, complete records with plausible ranges, so prose or malformed model
responses fall through to the food databases instead of reaching the user.
"""

import json
import os
import re

import requests

from app.core.exceptions import ProviderNotConfiguredError, NutritionProviderError
from app.nutrition.portions import MAX_QUANTITY, number


GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# "-latest" aliases track Google's newest stable models, so the provider keeps
# working when a pinned model is retired. Pinned names remain as fallbacks.
MODEL_CANDIDATES = (
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
    "gemini-2.5-flash",
)
TIMEOUT_SECONDS = 10
CORE_KEYS = ("calories", "protein", "carbohydrates", "fats")
OPTIONAL_KEYS = ("fiber", "sugars", "sodium_mg")

# The first model that answered; later searches skip the retired ones.
_working_model = None


def _extract_payload(data):
    if "food_name" in data or "name" in data:
        return data
    candidates = []
    for candidate in data.get("candidates") or []:
        content = candidate.get("content") if isinstance(candidate, dict) else None
        for part in (content or {}).get("parts") or []:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                candidates.append(part["text"])
    for text in candidates:
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
        try:
            parsed = json.loads(cleaned)
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def _record(payload, query):
    if str(payload.get("status", "")).lower() in {"not_found", "unknown", "no_match"}:
        return None

    name = payload.get("food_name") or payload.get("name")
    if not isinstance(name, str) or not name.strip():
        return None
    serving_size = number(payload.get("serving_size"))
    if serving_size is None or not 0 < serving_size <= MAX_QUANTITY:
        serving_size = 100
    serving_unit = str(payload.get("serving_unit") or "g").lower()
    if serving_unit in {"gram", "grams", "gramme", "grammes"}:
        serving_unit = "g"
    elif serving_unit in {"milliliter", "milliliters", "millilitre", "millilitres"}:
        serving_unit = "ml"
    if serving_unit not in {"g", "ml"}:
        serving_unit = "g"

    values = {}
    for key in (*CORE_KEYS, *OPTIONAL_KEYS):
        raw = payload.get(key)
        if key == "fats" and raw is None:
            raw = payload.get("fat")
        value = number(raw)
        maximum = 1000 if key == "calories" else (100_000 if key == "sodium_mg" else 100)
        if value is not None and value <= maximum:
            values[key] = value
        else:
            values[key] = None

    if any(values[key] is None for key in CORE_KEYS):
        return None
    if values["calories"] > 1000 or any(values[key] > 100 for key in ("protein", "carbohydrates", "fats") if values[key] is not None):
        return None
    # Energy must roughly agree with the macros (4/4/9 kcal per gram; fibre
    # and rounding explain modest gaps). A wildly inconsistent record is a
    # model hallucination, and the food databases answer instead.
    computed = 4 * values["protein"] + 4 * values["carbohydrates"] + 9 * values["fats"]
    if abs(values["calories"] - computed) > max(30, 0.35 * computed):
        return None

    portions = {}
    piece_grams = number(payload.get("piece_grams"))
    if piece_grams is not None and 1 <= piece_grams <= 2000 and serving_unit == "g":
        portions["piece"] = piece_grams

    return {
        "name": name.strip()[:200],
        "serving_size": serving_size,
        "serving_unit": serving_unit,
        "portions": portions,
        **values,
        "source_name": "Google Gemini estimate",
        "source_url": "https://ai.google.dev/gemini-api/docs",
        "provider_query": query,
    }


def search_food(food_name):
    api_key = (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
    )
    if not api_key:
        raise ProviderNotConfiguredError("GEMINI_API_KEY is not configured")

    global _working_model
    prompt = (
        "Return only a JSON object for the exact food below. Give nutrition "
        "per 100 g (or per 100 ml for a liquid), reflecting the preparation "
        "words in the query. Do not invent a branded product. For mixed or "
        "homemade dishes, provide a reasonable estimate. Use null for an "
        "unknown optional macro. Required keys are food_name, serving_size, "
        "serving_unit, calories, protein, carbohydrates, fats, fiber, sugars, "
        "sodium_mg, piece_grams. piece_grams is the typical weight in grams of "
        "one piece when the food is counted in pieces (one roti, one egg, one "
        "samosa); use null when pieces make no sense for the food. Use "
        "status=not_found when the food is not identifiable.\n\n"
        f"Food query: {food_name}"
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
        },
    }

    configured = os.getenv("GEMINI_MODEL")
    models = [m for m in (configured, _working_model, *MODEL_CANDIDATES) if m]
    models = list(dict.fromkeys(models))

    response = None
    for model in models:
        # The key travels in a header, never in the URL, so request errors
        # and logs cannot leak it.
        response = requests.post(
            GEMINI_API_URL.format(model=model),
            headers={"x-goog-api-key": api_key},
            json=body,
            timeout=TIMEOUT_SECONDS,
        )
        # A retired model returns 404; an overloaded one 429/500/503.
        # Either way the next known model may still answer.
        if response.status_code in (404, 429, 500, 503) and model != models[-1]:
            continue
        _working_model = model
        break
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise NutritionProviderError("Gemini returned an invalid response")
    record = _record(_extract_payload(data) or {}, food_name)
    if record is None and data.get("candidates"):
        raise NutritionProviderError("Gemini returned invalid nutrition data")
    return record
