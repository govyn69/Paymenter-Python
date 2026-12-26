"""Pytest configuration and fixtures for Paymenter Python tests."""

import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.gettempdir(), "paymenter_test.db")
os.environ["APP_ENV"] = "testing"
os.environ["APP_SECRET"] = "testsecret123"
os.environ["SESSION_SECRET_KEY"] = "testsession123"
os.environ["ADMIN_EMAIL"] = "admin@example.com"
os.environ["ADMIN_PASSWORD"] = "testadmin123"
os.environ["ADMIN_NAME"] = "Test Administrator"

import importlib

import app.config
import app.database
import app.core.security
import app.core.init_db

importlib.reload(app.config)
import app.database as dbmod

# NOTE: app.database.module-level `settings`/`engine` may still reference the
# pre-reload settings. We rebuild engine/session here against the test DB.
TEST_ENGINE = create_engine(
    app.config.settings.DATABASE_URL,
    connect_args={"check_same_thread": False},
)
TEST_SESSION = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


def override_get_db():
    db = TEST_SESSION()
    try:
        yield db
    finally:
        db.close()


import main  # noqa: E402

main.app.dependency_overrides[dbmod.get_db] = override_get_db

from app.database import Base  # noqa: E402

Base.metadata.create_all(bind=TEST_ENGINE)
from app.core.init_db import ensure_default_data  # noqa: E402

ensure_default_data(TEST_SESSION())


@pytest.fixture
def test_client():
    return TestClient(main.app)


@pytest.fixture
def db_session():
    db = TEST_SESSION()
    try:
        yield db
    finally:
        db.close()
