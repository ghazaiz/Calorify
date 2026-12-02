import logging

from app.core.exceptions import NutritionProviderError, ProviderNotConfiguredError
from app.nutrition.meal_query import FOOD_ALIASES
from app.nutrition.matching import normalize_query
from app.nutrition.portions import MAX_QUANTITY, NUTRIENTS, number, scale_food
from app.nutrition.providers.open_food_facts import search_food as search_off_food
from app.nutrition.providers.usda import search_food as search_usda_food
from app.nutrition.providers.gemini import search_food as search_gemini_food


logger = logging.getLogger(__name__)

# Reference portions for the biryani and ingredient lookups.
BIRYANI_REFERENCES = {
    "biryani rice": {
        "name": "Biryani rice", "serving_size": 125, "calories": 161,
        "protein": 3.5, "carbohydrates": 31, "fats": 2.3, "fiber": 1.1,
        "sugars": 0.4, "sodium_mg": 204,
        "source_name": "Tilda seasoned basmati rice reference",
        "source_url": "https://www.tilda.com/en-ie/products/steamed-pilau-basmati-rice/",
    },
    "vegetable biryani": {
        "name": "Vegetable biryani", "serving_size": 250, "calories": 298,
        "protein": 6, "carbohydrates": 50.6, "fats": 6.9, "fiber": 4.8,
        "sugars": 3.8, "sodium_mg": 636,
        "source_name": "Tilda vegetable biryani label",
        "source_url": "https://www.tilda.com/products/easy-meals-vegetable-biryani/",
    },
    "cooked chicken thigh": {
        "name": "Cooked chicken thigh", "serving_size": 100, "calories": 179,
        "protein": 24.76, "carbohydrates": 0, "fats": 8.15, "fiber": 0, "sugars": 0,
        "source_name": "USDA roasted chicken thigh, meat only",
        "source_url": "https://www.ars.usda.gov/ARSUserFiles/80400535/Data/SR/SR28/reports/sr28fg05.pdf",
    },
    "plain cooked rice": {
        "name": "Plain cooked rice", "serving_size": 100, "calories": 130,
        "protein": 2.69, "carbohydrates": 28.17, "fats": 0.28, "fiber": 0.4,
        "source_name": "USDA cooked white long-grain rice",
        "source_url": "https://www.ars.usda.gov/ARSUserFiles/80400535/Data/SR/SR28/reports/sr28fg20.pdf",
    },
    "ghee": {
        "name": "Ghee", "serving_size": 100, "calories": 876,
        "protein": 0.28, "carbohydrates": 0, "fats": 99.48, "fiber": 0, "sugars": 0,
        "source_name": "USDA butter oil reference",
        "source_url": "https://www.ars.usda.gov/ARSUserFiles/80400525/Data/SR/sr28/reports/sr28fg01.pdf",
    },
    "cooked chicken breast": {
        "name": "Cooked chicken breast", "serving_size": 100, "calories": 165,
        "protein": 31.02, "carbohydrates": 0, "fats": 3.57, "fiber": 0,
        "sugars": 0, "sodium_mg": 74,
        "source_name": "USDA roasted chicken breast",
        "source_url": "https://fdc.nal.usda.gov/food-details/171477/nutrients",
    },
    "chicken biryani": {
        "name": "Chicken biryani", "serving_size": 100, "calories": 141,
        "protein": 8.8, "carbohydrates": 18.5, "fats": 3.2, "fiber": 1.4,
        "sugars": 3.4, "sodium_mg": 180,
        "source_name": "Tesco chicken tikka biryani label",
        "source_url": "https://www.tesco.com/shop/en-GB/products/321964065",
    },
}

# Small, clearly labelled offline references keep common searches usable when
# internet access is temporarily unavailable. Live providers always run first.
OFFLINE_REFERENCES = {
    "egg": {
        "name": "Egg, whole, cooked", "serving_size": 100, "calories": 155,
        "protein": 12.6, "carbohydrates": 1.1, "fats": 10.6,
        "fiber": 0, "sugars": 1.1, "sodium_mg": 124,
        "portions": {"piece": 50},
        "source_name": "USDA cooked whole egg reference",
        "source_url": "https://fdc.nal.usda.gov/food-details/173424/nutrients",
    },
    "boiled egg": {
        "name": "Boiled egg", "serving_size": 100, "calories": 155,
        "protein": 12.6, "carbohydrates": 1.1, "fats": 10.6,
        "fiber": 0, "sugars": 1.1, "sodium_mg": 124,
        "portions": {"piece": 50},
        "source_name": "USDA hard-boiled egg reference",
        "source_url": "https://fdc.nal.usda.gov/food-details/173424/nutrients",
    },
    "boiled rice": {
        "name": "Boiled white rice", "serving_size": 100, "calories": 130,
        "protein": 2.7, "carbohydrates": 28.2, "fats": 0.3,
        "fiber": 0.4, "sugars": 0.1, "sodium_mg": 1,
        "source_name": "USDA cooked white rice reference",
        "source_url": "https://fdc.nal.usda.gov/food-details/169756/nutrients",
    },
    "cooked rice": {
        "name": "Cooked white rice", "serving_size": 100, "calories": 130,
        "protein": 2.7, "carbohydrates": 28.2, "fats": 0.3,
        "fiber": 0.4, "sugars": 0.1, "sodium_mg": 1,
        "source_name": "USDA cooked white rice reference",
        "source_url": "https://fdc.nal.usda.gov/food-details/169756/nutrients",
    },
    "chicken breast": BIRYANI_REFERENCES["cooked chicken breast"],
    "chicken karahi": {
        "name": "Chicken karahi", "serving_size": 100, "calories": 190,
        "protein": 15, "carbohydrates": 5, "fats": 12,
        "fiber": 1, "sugars": 2, "sodium_mg": 280,
        "source_name": "Estimated Pakistani-style chicken karahi reference",
    },
    "chapati": {
        "name": "Chapati (roti)", "serving_size": 100, "calories": 297,
        "protein": 11, "carbohydrates": 55, "fats": 4.5,
        "fiber": 10, "sugars": 2, "sodium_mg": 400,
        "portions": {"piece": 40},
        "source_name": "Estimated plain chapati reference",
    },
    "naan": {
        "name": "Plain naan", "serving_size": 100, "calories": 262,
        "protein": 8.7, "carbohydrates": 45, "fats": 5.1,
        "fiber": 2, "sugars": 3, "sodium_mg": 400,
        "portions": {"piece": 90},
        "source_name": "Estimated plain naan reference",
    },
    "paratha": {
        "name": "Plain paratha", "serving_size": 100, "calories": 326,
        "protein": 7.5, "carbohydrates": 42, "fats": 13.5,
        "fiber": 3, "sugars": 1, "sodium_mg": 350,
        "portions": {"piece": 80},
        "source_name": "Estimated plain paratha reference",
    },
    "cooked lentils": {
        "name": "Cooked lentils (daal)", "serving_size": 100, "calories": 116,
        "protein": 9, "carbohydrates": 20, "fats": 0.4,
        "fiber": 7.9, "sugars": 1.8, "sodium_mg": 2,
        "source_name": "USDA cooked lentils reference",
        "source_url": "https://fdc.nal.usda.gov/food-details/175238/nutrients",
    },
    "seekh kebab": {
        "name": "Seekh kebab", "serving_size": 100, "calories": 270,
        "protein": 18, "carbohydrates": 7, "fats": 19,
        "fiber": 1, "sugars": 1, "sodium_mg": 500,
        "source_name": "Estimated seekh kebab reference",
    },
    "omelette": {
        "name": "Plain omelette", "serving_size": 100, "calories": 154,
        "protein": 10, "carbohydrates": 1.5, "fats": 12,
        "fiber": 0, "sugars": 1, "sodium_mg": 350,
        "source_name": "Estimated plain omelette reference",
    },
    "chai": {
        "name": "Chai with milk", "serving_size": 100, "calories": 50,
        "protein": 2, "carbohydrates": 5, "fats": 2,
        "fiber": 0, "sugars": 4, "sodium_mg": 30,
        "source_name": "Estimated milk chai reference",
    },
}


def _reference_result(record, quantity, unit):
    reference = {"serving_unit": "g", **record}
    selected = scale_food(reference, quantity if quantity is not None else record["serving_size"], unit or "g")
    return {
        "source": "reference", "source_name": record.get("source_name", "Reference estimate"),
        "reference": reference,
        "food": selected or scale_food(reference, record["serving_size"], "g"),
        "portion_unavailable": selected is None, "estimate": True,
    }


def search_food(food_name, quantity=None, meat_weight_grams=None, *, unit=None):
    food_name = normalize_query(food_name)
    if not food_name or meat_weight_grams is not None:
        return None
    key = food_name.lower()
    if key in BIRYANI_REFERENCES and key not in {"chicken biryani", "vegetable biryani"}:
        return _reference_result(BIRYANI_REFERENCES[key], quantity, unit)
    if key in {"biriyani", "briyani", "chicken biriyani", "chicken briyani"}:
        food_name = key.replace("biriyani", "biryani").replace("briyani", "biryani")
    food_name = FOOD_ALIASES.get(food_name.lower(), food_name)

    best = None
    estimate_result = None
    provider_responded = False
    provider_failed = False
    for source, lookup in (
        ("gemini", search_gemini_food),
        ("usda", search_usda_food),
        ("open_food_facts", search_off_food),
    ):
        try:
            food = lookup(food_name)
        except ProviderNotConfiguredError:
            continue
        except Exception as error:
            provider_failed = True
            # Log the exception type and HTTP status only: error messages can
            # embed request URLs, which must never reach logs with secrets.
            status = getattr(getattr(error, "response", None), "status_code", None)
            logger.warning(
                "%s lookup failed (%s%s)",
                source,
                type(error).__name__,
                f", HTTP {status}" if status else "",
            )
            continue

        if food is None:
            provider_responded = True
            continue
        if (
            not isinstance(food, dict)
            or not isinstance(food.get("name"), str)
            or number(food.get("serving_size")) is None
            or food.get("serving_unit") not in {"g", "ml"}
            or not isinstance(food.get("portions", {}), dict)
        ):
            provider_failed = True
            logger.warning("%s returned invalid nutrition data", source)
            continue
        provider_responded = True

        basis_unit = food["serving_unit"]
        amount = quantity if quantity is not None else food["serving_size"]
        requested_unit = unit or (basis_unit if quantity is None else "g")
        selected = scale_food(food, amount, requested_unit)
        fallback = scale_food(food, food["serving_size"], basis_unit)
        result = {
            "source": source,
            "source_name": food.get("source_name") or {
                "gemini": "Google Gemini estimate",
                "usda": "USDA FoodData Central",
                "open_food_facts": "Open Food Facts",
            }.get(source, source),
            "food": selected or fallback,
            "reference": food,
            "portion_unavailable": selected is None,
            "estimate": source == "gemini",
        }
        if selected and selected["complete"]:
            # Gemini is useful for dishes that databases do not cover, but a
            # complete verified database record wins when one is available.
            if source == "gemini":
                estimate_result = result
                continue
            return result
        if best is None or (best["portion_unavailable"] and selected is not None):
            best = result
    if estimate_result is not None and (
        best is None
        or best["portion_unavailable"]
        or not best["food"].get("complete")
    ):
        return estimate_result
    if best is None and food_name.lower() in {"biryani", "chicken biryani", "vegetable biryani"}:
        record = BIRYANI_REFERENCES["chicken biryani" if food_name.lower() == "chicken biryani" else "vegetable biryani"]
        return _reference_result(record, quantity, unit)
    if food_name.lower() in OFFLINE_REFERENCES and (
        (best is None and provider_failed)
        or (best is not None and best["portion_unavailable"])
    ):
        offline = _reference_result(OFFLINE_REFERENCES[food_name.lower()], quantity, unit)
        if best is None or not offline["portion_unavailable"]:
            return offline
    if provider_failed and not provider_responded:
        raise NutritionProviderError("Nutrition databases are unavailable")
    return best


def label_result(name, label_grams, serving_grams, nutrients):
    reference = {
        "name": name, "serving_size": label_grams, "serving_unit": "g",
        "source_name": "Nutrition label you entered", **nutrients,
    }
    return {
        "source": "user_label", "source_name": "Nutrition label you entered", "reference": reference,
        "food": scale_food(reference, serving_grams, "g"),
        "portion_unavailable": False,
    }


def search_meal(items, *, name=None, yield_grams=None, serving_grams=None):
    components = []
    for food_name, amount, unit in items:
        result = search_food(food_name, amount, unit=unit)
        if result is None:
            raise LookupError(f"No nutrition match for {food_name}. Try a more specific name.")
        if result["portion_unavailable"]:
            raise ValueError(f"Enter a measured amount in a supported unit for {food_name}.")
        food = result["food"]
        components.append({
            **food, "source": result["source"], "estimate": result.get("estimate", False),
        })

    grams = [food["quantity_grams"] for food in components]
    weighed = all(weight is not None for weight in grams)
    size, unit = (sum(grams), "g") if weighed else (1, "serving")
    if size > MAX_QUANTITY:
        raise ValueError(f"Enter a combined weight of {MAX_QUANTITY:,} g or less.")
    reference = {
        "name": name or " + ".join(food["name"] for food in components)[:200],
        "serving_size": yield_grams if yield_grams is not None else size,
        "serving_unit": "g" if yield_grams is not None else unit,
        **{
            key: sum(food[key] for food in components)
            if all(food[key] is not None for food in components) else None
            for key in NUTRIENTS
        },
    }
    return {
        "source": "recipe" if yield_grams is not None else "meal",
        "source_name": "Recipe portion" if yield_grams is not None else "Ingredient totals",
        "reference": reference,
        "food": scale_food(
            reference, serving_grams if yield_grams is not None else size, reference["serving_unit"],
        ),
        "recipe_yield": yield_grams,
        "components": components, "portion_unavailable": False,
        "estimate": any(food["estimate"] for food in components),
    }
