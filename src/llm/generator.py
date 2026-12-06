"""Natural language -> validated PostgreSQL, with a bounded self-correction loop."""

import re
from dataclasses import dataclass
from functools import lru_cache

from openai import OpenAI

from src.config import load_config, logger
from src.database.validator import QueryValidationError, explain_query, validate_read_only


class LLMUnavailableError(Exception):
    """The model endpoint could not be reached or returned no content."""


class GenerationFailedError(Exception):
    """Every attempt produced SQL that failed validation."""


class RequestRefusedError(Exception):
    """The request asks for a change to data or schema; this service is read-only."""


REFUSAL_TOKEN = "READ_ONLY_REFUSAL"


@dataclass(frozen=True)
class GenerationResult:
    sql: str
    attempts: int


def build_system_prompt(schema_context: str, pg_version: str) -> str:
    return f"""You are a PostgreSQL expert. Write queries for: {pg_version}

RULES:
1. Return EXACTLY ONE valid PostgreSQL query.
2. Use only the tables and columns in the schema below.
3. The query MUST be read-only (SELECT). Never use DROP, DELETE, INSERT, UPDATE, ALTER or any other statement that changes data or schema.
4. If the request asks to change data or schema, reply with exactly {REFUSAL_TOKEN} and nothing else.
5. Output raw SQL only. No markdown, no explanation.

SCHEMA:
{schema_context}
"""


_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCED_SQL = re.compile(r"```(?:sql)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def extract_sql(text: str) -> str:
    """Pull the SQL out of a model reply.

    Drops reasoning blocks (``<think>...</think>``, emitted by some local
    models), then prefers the first fenced code block, else the whole reply.
    """
    text = _THINK_BLOCK.sub("", text or "")
    match = _FENCED_SQL.search(text)
    if match:
        return match.group(1).strip()
    return text.strip()


@lru_cache()
def _client() -> OpenAI:
    config = load_config()
    return OpenAI(
        base_url=config.openai_api_base,
        api_key=config.openai_api_key,
        timeout=config.llm_timeout_seconds,
    )


def chat_complete(messages: list[dict]) -> str:
    """One chat completion against the configured OpenAI-compatible endpoint."""
    config = load_config()
    options = {"reasoning_effort": config.reasoning_effort} if config.reasoning_effort else {}
    try:
        response = _client().chat.completions.create(
            model=config.target_model,
            messages=messages,
            temperature=0.0,
            **options,
        )
    except Exception as e:  # network, auth, unknown model ...
        logger.error("LLM call failed: %s", e)
        raise LLMUnavailableError(f"Could not reach the model endpoint: {e}") from e

    content = response.choices[0].message.content if response.choices else None
    if not content:
        raise LLMUnavailableError("The model returned an empty response.")
    return content


def generate_sql(nl_query: str, schema_context: str, pg_version: str, conn) -> GenerationResult:
    """Generate SQL, validate it, and feed validation errors back until it passes.

    Raises ``GenerationFailedError`` after ``MAX_RETRIES`` rejected attempts,
    ``RequestRefusedError`` if the model flags the request as a write, or
    ``LLMUnavailableError`` if the model cannot be reached. Even when the
    model ignores the refusal rule, the validator still blocks any write.
    """
    config = load_config()
    system_prompt = build_system_prompt(schema_context, pg_version)
    last_error: str | None = None

    for attempt in range(1, config.max_retries + 1):
        user_prompt = f"Request: {nl_query}"
        if last_error:
            user_prompt += (
                "\n\nYour previous query was rejected with this error. "
                f"Return a corrected query:\n{last_error}"
            )

        logger.info("Model %s, attempt %d/%d", config.target_model, attempt, config.max_retries)
        reply = chat_complete(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )
        sql = extract_sql(reply)
        if sql.strip().strip(";").upper() == REFUSAL_TOKEN:
            raise RequestRefusedError(
                "This service only generates read-only queries; the request asks to modify data."
            )

        try:
            sql = validate_read_only(sql)
            explain_query(sql, conn, timeout_ms=config.statement_timeout_ms)
        except QueryValidationError as e:
            last_error = str(e)
            logger.warning("Attempt %d rejected: %s", attempt, last_error)
            continue

        return GenerationResult(sql=sql, attempts=attempt)

    raise GenerationFailedError(
        f"No valid read-only query after {config.max_retries} attempts. Last error: {last_error}"
    )
