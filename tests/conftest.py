"""Shared fixtures for the acceptance suite."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture(scope="session")
def search_client() -> TestClient:
    """Single TestClient for the whole session — keeps the e5 model loaded once."""
    return TestClient(app)
