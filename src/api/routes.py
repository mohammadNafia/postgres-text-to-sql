from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
import psycopg2

from src.config import load_config, logger
from src.database.schema import build_schema_context, fetch_pg_version
from src.llm.generator import generate_sql

router = APIRouter()
config = load_config()

class QueryRequest(BaseModel):
    natural_language_query: str

class QueryResponse(BaseModel):
    sql: str
    message: str
    pg_version: str

def get_db():
    conn = None
    try:
        conn = psycopg2.connect(config.database_url)
        yield conn
    except psycopg2.Error as e:
        logger.critical(f"DB connection failed: {e}")
        raise HTTPException(status_code=500, detail="Database is down")
    finally:
        if conn:
            conn.close()

@router.post("/generate", response_model=QueryResponse)
def handle_generate(req: QueryRequest, conn=Depends(get_db)):
    logger.info(f"Got query: '{req.natural_language_query}'")
    
    try:
        version = fetch_pg_version(conn)
        schema = build_schema_context(conn)
        
        sql = generate_sql(
            nl_query=req.natural_language_query,
            schema_context=schema,
            pg_version=version,
            conn=conn
        )
        
        return QueryResponse(
            sql=sql,
            message="Passed EXPLAIN check.",
            pg_version=version
        )
        
    except ValueError as e:
        logger.error(f"Failed to generate: {e}")
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.exception("Crash during generation")
        raise HTTPException(status_code=500, detail="Internal server error")
