import pytest

from src.database import validator
from src.llm import generator
from src.llm.generator import (
    GenerationFailedError,
    RequestRefusedError,
    extract_sql,
    generate_sql,
)


@pytest.mark.parametrize(
    "reply,expected",
    [
        ("SELECT 1", "SELECT 1"),
        ("```sql\nSELECT 1\n```", "SELECT 1"),
        ("Sure:\n```\nSELECT 2\n```\nDone.", "SELECT 2"),
        ("<think>the user wants orders</think>\nSELECT * FROM orders", "SELECT * FROM orders"),
        ("<think>a\nb</think>```sql\nSELECT 3;\n```", "SELECT 3;"),
        (None, ""),
    ],
)
def test_extract_sql(reply, expected):
    assert extract_sql(reply) == expected


class ScriptedModel:
    """Replays canned replies and records the prompts it was sent."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, messages):
        self.prompts.append(messages[-1]["content"])
        return self.replies.pop(0)


@pytest.fixture
def no_db(monkeypatch):
    explained = []
    monkeypatch.setattr(generator, "explain_query", lambda sql, conn, timeout_ms: explained.append(sql))
    return explained


def run(model, monkeypatch):
    monkeypatch.setattr(generator, "chat_complete", model)
    return generate_sql("q", "schema", "PostgreSQL 18", conn=None)


def test_first_valid_answer_is_returned(monkeypatch, no_db):
    result = run(ScriptedModel(["SELECT * FROM orders"]), monkeypatch)
    assert (result.sql, result.attempts) == ("SELECT * FROM orders", 1)
    assert no_db == ["SELECT * FROM orders"]


def test_unsafe_answer_is_never_explained_and_error_is_fed_back(monkeypatch, no_db):
    model = ScriptedModel(["SELECT 1; DROP TABLE orders", "SELECT 1"])
    result = run(model, monkeypatch)
    assert result.attempts == 2
    assert no_db == ["SELECT 1"]  # the stacked statement never reached the database
    assert "exactly one" in model.prompts[1].lower()


def test_explain_error_is_fed_back(monkeypatch):
    def fake_explain(sql, conn, timeout_ms):
        if "ordres" in sql:
            raise validator.QueryValidationError('relation "ordres" does not exist')

    monkeypatch.setattr(generator, "explain_query", fake_explain)
    model = ScriptedModel(["SELECT * FROM ordres", "SELECT * FROM orders"])
    result = run(model, monkeypatch)
    assert result.sql == "SELECT * FROM orders"
    assert 'relation "ordres" does not exist' in model.prompts[1]


def test_gives_up_after_max_retries(monkeypatch, no_db):
    with pytest.raises(GenerationFailedError):
        run(ScriptedModel(["DELETE FROM orders"] * 3), monkeypatch)
    assert no_db == []


def test_refusal_token_stops_immediately(monkeypatch, no_db):
    model = ScriptedModel(["READ_ONLY_REFUSAL"])
    with pytest.raises(RequestRefusedError):
        run(model, monkeypatch)
    assert len(model.prompts) == 1
