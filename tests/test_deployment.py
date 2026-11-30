import pytest
from sqlalchemy import text

from app import create_app
from app.core.extensions import db
from app.core.config import Config
from app.version import APP_VERSION


def test_readiness_reports_the_version_with_initialized_schema():
    response = create_app().test_client().get("/healthz")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "version": APP_VERSION}


def test_readiness_fails_when_the_schema_is_missing():
    app = create_app()
    with app.app_context():
        db.session.execute(text("DROP TABLE meals"))
        db.session.commit()

    response = app.test_client().get("/healthz")
    assert response.status_code == 503
    assert response.get_json() == {"status": "unavailable"}


def test_production_configuration_requires_secret_and_database(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="Production requires"):
        Config.configure_production({})


def test_production_configuration_sets_secure_runtime_values(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "test-secret")
    monkeypatch.setenv("DATABASE_URL", "sqlite:////tmp/calorify.db")
    settings = {}

    Config.configure_production(settings)

    assert settings == {
        "SECRET_KEY": "test-secret",
        "SQLALCHEMY_DATABASE_URI": "sqlite:////tmp/calorify.db",
        "DEBUG": False,
        "SESSION_COOKIE_SECURE": True,
    }


def test_nonproduction_configuration_does_not_override_settings(monkeypatch):
    monkeypatch.setenv("APP_ENV", "testing")
    settings = {"DEBUG": True}

    Config.configure_production(settings)

    assert settings == {"DEBUG": True}
