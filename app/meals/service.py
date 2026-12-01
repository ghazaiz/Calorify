from math import floor, isfinite

from app.core.exceptions import InvalidMealTypeError
from app.core.extensions import db
from app.meals.models import Meal
from app.core.time import today_local


ALLOWED_MEAL_TYPES = {
    "breakfast",
    "lunch",
    "dinner",
    "snack"
}


def add_meal(
    user_id,
    food_name,
    meal_type,
    quantity,
    serving_unit,
    calories,
    protein,
    carbohydrates,
    fats,
    meal_date=None
):
    if not isinstance(meal_type, str) or meal_type.lower() not in ALLOWED_MEAL_TYPES:
        raise InvalidMealTypeError(
            "Invalid meal type. Use breakfast, lunch, dinner, or snack"
        )

    quantity = _positive_number(quantity, "Quantity")
    calories = _nonnegative_number(calories, "Calories")
    protein = _nonnegative_number(protein, "Protein")
    carbohydrates = _nonnegative_number(carbohydrates, "Carbohydrates")
    fats = _nonnegative_number(fats, "Fat")

    meal = Meal(
        user_id=user_id,
        food_name=food_name,
        meal_type=meal_type.lower(),
        quantity=quantity,
        serving_unit=serving_unit,
        calories=calories,
        protein=protein,
        carbohydrates=carbohydrates,
        fats=fats,
        date=meal_date or today_local()
    )

    db.session.add(meal)
    db.session.commit()

    return meal


def get_user_meals(user_id, meal_date=None):
    query = Meal.query.filter_by(user_id=user_id)
    if meal_date is not None:
        query = query.filter_by(date=meal_date)
    return query.order_by(
        Meal.date.desc(),
        Meal.created_at.desc()
    ).all()


def get_user_meal(meal_id, user_id):
    return Meal.query.filter_by(
        meal_id=meal_id,
        user_id=user_id
    ).first()


def update_meal(
    meal,
    food_name,
    meal_type,
    quantity,
    serving_unit,
    calories,
    protein,
    carbohydrates,
    fats,
    meal_date=None
):
    if not isinstance(meal_type, str) or meal_type.lower() not in ALLOWED_MEAL_TYPES:
        raise InvalidMealTypeError(
            "Invalid meal type. Use breakfast, lunch, dinner, or snack"
        )

    quantity = _positive_number(quantity, "Quantity")
    calories = _nonnegative_number(calories, "Calories")
    protein = _nonnegative_number(protein, "Protein")
    carbohydrates = _nonnegative_number(carbohydrates, "Carbohydrates")
    fats = _nonnegative_number(fats, "Fat")

    # API callers that only change a quantity still get the same deterministic
    # scaling as the edit dialog. Explicitly edited nutrition values are kept.
    if serving_unit == meal.serving_unit and quantity != meal.quantity:
        old_values = (meal.calories, meal.protein, meal.carbohydrates, meal.fats)
        new_values = (calories, protein, carbohydrates, fats)
        if all(abs(new - old) < 1e-9 for new, old in zip(new_values, old_values)):
            factor = quantity / meal.quantity
            calories, protein, carbohydrates, fats = (
                floor(value * factor * 100 + 0.5) / 100
                for value in old_values
            )

    meal.food_name = food_name
    meal.meal_type = meal_type.lower()
    meal.quantity = quantity
    meal.serving_unit = serving_unit
    meal.calories = calories
    meal.protein = protein
    meal.carbohydrates = carbohydrates
    meal.fats = fats

    if meal_date is not None:
        meal.date = meal_date

    db.session.commit()

    return meal


def delete_meal(meal):
    db.session.delete(meal)
    db.session.commit()


def _positive_number(value, label):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{label} must be a number") from None
    if not isfinite(value) or value <= 0:
        raise ValueError(f"{label} must be positive and finite")
    return value


def _nonnegative_number(value, label):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{label} must be a number") from None
    if not isfinite(value) or value < 0:
        raise ValueError(f"{label} must be non-negative and finite")
    return value
