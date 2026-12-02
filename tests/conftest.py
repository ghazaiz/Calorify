import pytest

from app import create_app
from app.core.config import Config
from app.core.extensions import db


@pytest.fixture(autouse=True)
def no_live_gemini(monkeypatch):
    # A developer .env may hold a real key; tests must never call the live API.
    for name in ("GEMINI_API_KEY", "GOOGLE_GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def reset_database(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{tmp_path / 'calorify-test.db'}")
    app = create_app()
    with app.app_context():
        db.create_all()
        db.engine.dispose()
