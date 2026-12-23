from pathlib import Path
import json

import pytest
from fastapi.testclient import TestClient

from atomguard.app import create_app
from atomguard.trace import normalize

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    for var in (
        "SMALLEST_API_KEY",
        "GROQ_API_KEY",
        "LLM_API_KEY",
        "LLM_BASE_URL",
        "LLM_MODEL",
        "ATOMS_DEMO_URL",
        "WAVES_VOICE_ID",
    ):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture()
def example():
    return json.loads((ROOT / "examples" / "atoms-call.json").read_text())


@pytest.fixture()
def sample():
    def load(n):
        return normalize(
            json.loads((ROOT / "atomguard" / "samples" / f"{n}.json").read_text())
        )

    return load


@pytest.fixture()
def client(tmp_path):
    with TestClient(create_app(tmp_path / "tests.db")) as c:
        yield c
