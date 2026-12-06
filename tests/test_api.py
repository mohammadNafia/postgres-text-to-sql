import pytest
from fastapi.testclient import TestClient

from src.api import routes
from src.llm.generator import (
    GenerationFailedError,
    GenerationResult,
    LLMUnavailableError,
    RequestRefusedError,
)
from src.main import app


@pytest.fixture
def client(monkeypatch):
    app.dependency_overrides[routes.get_db] = lambda: None
    monkeypatch.setattr(routes, "fetch_pg_version", lambda conn: "PostgreSQL 18")
    monkeypatch.setattr(routes, "build_schema_context", lambda conn: "schema")
    yield TestClient(app)
    app.dependency_overrides.clear()


def answer(monkeypatch, outcome):
    def fake(**kwargs):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(routes, "generate_sql", fake)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_success(client, monkeypatch):
    answer(monkeypatch, GenerationResult(sql="SELECT 1", attempts=2))
    body = client.post("/generate", json={"natural_language_query": "one"}).json()
    assert body["sql"] == "SELECT 1"
    assert body["attempts"] == 2
    assert body["pg_version"] == "PostgreSQL 18"


@pytest.mark.parametrize(
    "error,status",
    [
        (RequestRefusedError("read-only"), 422),
        (GenerationFailedError("gave up"), 422),
        (LLMUnavailableError("down"), 503),
        (RuntimeError("boom"), 500),
    ],
)
def test_error_mapping(client, monkeypatch, error, status):
    answer(monkeypatch, error)
    assert client.post("/generate", json={"natural_language_query": "x"}).status_code == status


@pytest.mark.parametrize("query", ["", "x" * 2001])
def test_rejects_empty_and_oversized_input(client, query):
    assert client.post("/generate", json={"natural_language_query": query}).status_code == 422
