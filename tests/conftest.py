"""Shared pytest fixtures."""

import pytest

from app import create_app


@pytest.fixture()
def app(tmp_path):
    """A fresh application backed by a temporary SQLite file."""
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "DATABASE_PATH": str(tmp_path / "mintbook-test.sqlite"),
        }
    )
    yield application


@pytest.fixture()
def client(app):
    """A test client with its own cookie jar."""
    return app.test_client()
