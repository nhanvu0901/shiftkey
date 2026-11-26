import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def application_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("CACHE_MODE", "readwrite")
    monkeypatch.setenv("CACHE_DIR", str(tmp_path / "cache"))


@pytest.fixture
def notification_payload():
    path = Path(__file__).resolve().parents[2] / "data" / "notifications.json"
    return json.loads(path.read_text())
