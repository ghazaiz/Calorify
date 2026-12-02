from datetime import datetime
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash

from app.core.exceptions import EmailAlreadyRegisteredError
from app.core.extensions import db
from app.profile.models import User


def hash_password(password):
    return generate_password_hash(
        password,
        method="pbkdf2:sha256",
        salt_length=16
    )


def verify_password(password, password_hash):
    return check_password_hash(password_hash, password)


def register_user(username, email, password):
    email = email.strip().lower()
    existing_user = User.query.filter_by(email=email).first()

    if existing_user:
        raise EmailAlreadyRegisteredError(
            "Email already registered"
        )

    password_hash = hash_password(password)

    user = User(
        username=username,
        email=email,
        password_hash=password_hash,
        created_at=datetime.utcnow()
    )

    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if User.query.filter_by(email=email).first() is not None:
            raise EmailAlreadyRegisteredError("Email already registered") from None
        raise

    return user


def login_user(email, password):
    email = email.strip().lower()
    user = User.query.filter_by(email=email).first()

    if user and verify_password(password, user.password_hash):
        return user

    return None
