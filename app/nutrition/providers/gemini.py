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
DEFAULT_MODEL = "gemini-2.0-flash"
CORE_KEYS = ("calories", "protein", "carbohydrates", "fats")
OPTIONAL_KEYS = ("fiber", "sugars", "sodium_mg")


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

    return {
        "name": name.strip()[:200],
        "serving_size": serving_size,
        "serving_unit": serving_unit,
        "portions": {},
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

    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    prompt = (
        "Return only a JSON object for the exact food below. Give nutrition "
        "per 100 g (or per 100 ml for a liquid), reflecting the preparation "
        "words in the query. Do not invent a branded product. For mixed or "
        "homemade dishes, provide a reasonable estimate. Use null for an "
        "unknown optional macro. Required keys are food_name, serving_size, "
        "serving_unit, calories, protein, carbohydrates, fats, fiber, sugars, "
        "sodium_mg. Use status=not_found when the food is not identifiable.\n\n"
        f"Food query: {food_name}"
    )
    response = requests.post(
        GEMINI_API_URL.format(model=model),
        params={"key": api_key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
            },
        },
        timeout=5,
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise NutritionProviderError("Gemini returned an invalid response")
    record = _record(_extract_payload(data) or {}, food_name)
    if record is None and data.get("candidates"):
        raise NutritionProviderError("Gemini returned invalid nutrition data")
    return record
