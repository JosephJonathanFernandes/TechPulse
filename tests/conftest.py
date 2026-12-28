"""Shared pytest fixtures for TechPulse test suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.extensions import db
from app.models import Source, User
from scripts.seed_sources import seed_all


@pytest.fixture
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        seed_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def owner_user(app):
    return User.query.filter_by(username="owner").first()


@pytest.fixture
def sources_by_name(app):
    return {s.name: s for s in Source.query.all()}
