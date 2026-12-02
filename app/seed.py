"""Create a deterministic demo account for local demos and staging checks."""

from datetime import datetime, time, timedelta

from werkzeug.security import generate_password_hash

from app.core.extensions import db
from app.core.time import today_local
from app.meals.models import Meal
from app.profile.models import Profile, User


DEMO_EMAIL = "demo@example.invalid"
DEMO_USERNAME = "demo"

# Four ordinary meals per day make the weekly report useful immediately while
# keeping the fixture small enough to inspect and replace safely.
DEMO_MEALS = (
    ("Greek yogurt with berries", "breakfast", 350, "g", 360, 27, 42, 8),
    ("Chicken quinoa bowl", "lunch", 1, "serving", 620, 48, 70, 16),
    ("Apple with peanut butter", "snack", 1, "serving", 240, 7, 31, 11),
    ("Salmon with sweet potato", "dinner", 1, "serving", 680, 42, 56, 29),
)


def seed_demo_data(password, *, email=DEMO_EMAIL, username=DEMO_USERNAME, replace=False):
    """Create the demo user, profile, and seven days of meals.

    The command refuses to modify an existing account unless ``replace`` is
    explicitly requested. This prevents a staging convenience command from
    overwriting a real account by accident.
    """
    if not isinstance(password, str) or len(password) < 8:
        raise ValueError("The demo password must be at least 8 characters long.")

    email = email.strip().lower()
    username = username.strip()
    if not email or not username:
        raise ValueError("Demo email and username are required.")
    if len(email) > 120 or len(username) > 100:
        raise ValueError("Demo email must be at most 120 characters and username at most 100.")

    user = User.query.filter_by(email=email).first()
    if user is not None and not replace:
        raise ValueError(
            f"An account already exists for {email}. Re-run with --replace to refresh demo data."
        )

    try:
        if user is None:
            user = User(
                username=username,
                email=email,
                password_hash=generate_password_hash(
                    password, method="pbkdf2:sha256", salt_length=16
                ),
                created_at=datetime.utcnow(),
            )
            db.session.add(user)
            db.session.flush()
        else:
            user.username = username
            user.password_hash = generate_password_hash(
                password, method="pbkdf2:sha256", salt_length=16
            )
            Meal.query.filter_by(user_id=user.user_id).delete()
            Profile.query.filter_by(user_id=user.user_id).delete()

        db.session.add(
            Profile(
                user_id=user.user_id,
                age=28,
                sex="female",
                height_cm=165,
                weight_kg=65,
                activity_level="moderate",
                goal="maintain",
                weekly_loss=0.5,
            )
        )

        end_date = today_local()
        for day_offset in range(7):
            meal_date = end_date - timedelta(days=6 - day_offset)
            for meal_index, values in enumerate(DEMO_MEALS):
                (
                    food_name,
                    meal_type,
                    quantity,
                    serving_unit,
                    calories,
                    protein,
                    carbohydrates,
                    fats,
                ) = values
                db.session.add(
                    Meal(
                        user_id=user.user_id,
                        food_name=food_name,
                        meal_type=meal_type,
                        quantity=quantity,
                        serving_unit=serving_unit,
                        calories=calories,
                        protein=protein,
                        carbohydrates=carbohydrates,
                        fats=fats,
                        date=meal_date,
                        created_at=datetime.combine(
                            meal_date, time(8 + meal_index * 4)
                        ),
                    )
                )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    return user
