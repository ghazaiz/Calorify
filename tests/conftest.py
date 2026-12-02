import os

import pytest
import requests

from app import create_app
from app.core.config import Config
from app.core.extensions import db


@pytest.fixture(autouse=True)
def no_live_gemini(monkeypatch):
    # A developer .env may hold a real key; tests must never call the live API.
    for name in ("GEMINI_API_KEY", "GOOGLE_GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    # The provider remembers which model answered; tests start neutral.
    monkeypatch.setattr("app.nutrition.providers.gemini._working_model", None)


@pytest.fixture(autouse=True)
def no_live_network(monkeypatch):
    """Fail any real HTTP call deterministically so tests never depend on
    live provider availability or quotas. Provider tests replace
    ``requests.get``/``requests.post`` on their module, which bypasses this.
    ``RUN_INTEGRATION_TESTS=1`` opts the live-provider tests back in."""
    if os.environ.get("RUN_INTEGRATION_TESTS"):
        return

    def _blocked(self, method, url, *args, **kwargs):
        raise requests.exceptions.ConnectionError(
            f"live network disabled in tests: {method} {url}"
        )

    monkeypatch.setattr("requests.sessions.Session.request", _blocked)


@pytest.fixture(autouse=True)
def reset_database(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{tmp_path / 'calorify-test.db'}")
    app = create_app()
    with app.app_context():
        db.create_all()
        db.engine.dispose()
