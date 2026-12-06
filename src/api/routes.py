import psycopg2
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.config import load_config, logger
from src.database.connection import connect_read_only
from src.database.schema import build_schema_context, fetch_pg_version
from src.llm.generator import (
    GenerationFailedError,
    LLMUnavailableError,
    RequestRefusedError,
    generate_sql,
)

router = APIRouter()


class QueryRequest(BaseModel):
    natural_language_query: str = Field(min_length=1, max_length=2000)


class QueryResponse(BaseModel):
    sql: str
    message: str
    attempts: int
    pg_version: str


def get_db():
    """One read-only connection per request, always closed afterwards."""
    try:
        conn = connect_read_only(load_config().database_url)
    except psycopg2.Error as e:
        logger.critical("DB connection failed: %s", e)
        raise HTTPException(status_code=503, detail="Database is unavailable")
    try:
        yield conn
    finally:
        conn.close()


@router.get("/health")
def health():
    return {"status": "ok"}


@router.post("/generate", response_model=QueryResponse)
def handle_generate(req: QueryRequest, conn=Depends(get_db)):
    logger.info("Got query: %r", req.natural_language_query)

    try:
        version = fetch_pg_version(conn)
        schema = build_schema_context(conn)
        result = generate_sql(
            nl_query=req.natural_language_query,
            schema_context=schema,
            pg_version=version,
            conn=conn,
        )
    except RequestRefusedError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except GenerationFailedError as e:
        logger.error("Generation failed: %s", e)
        raise HTTPException(status_code=422, detail=str(e))
    except LLMUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception:
        logger.exception("Crash during generation")
        raise HTTPException(status_code=500, detail="Internal server error")

    return QueryResponse(
        sql=result.sql,
        message="Read-only check and EXPLAIN check passed.",
        attempts=result.attempts,
        pg_version=version,
    )
