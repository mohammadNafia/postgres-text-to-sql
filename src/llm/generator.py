from openai import OpenAI
from src.config import load_config, logger
from src.database.validator import is_select_only, dry_run_query, QueryValidationError

config = load_config()
client = OpenAI(
    base_url=config.openai_api_base,
    api_key=config.openai_api_key
)

def get_prompt(schema_context: str, pg_version: str) -> str:
    return f"""
You are a PostgreSQL DBA. Write queries for: {pg_version}

RULES:
1. Return EXACTLY ONE valid Postgres query.
2. Only use the tables and columns in the schema below.
3. Your output MUST be READ-ONLY (SELECT). No DROP, DELETE, INSERT, UPDATE, or ALTER.
4. Output raw SQL only. No markdown, no chat text.

SCHEMA:
{schema_context}
"""

import re

def strip_markdown(text: str) -> str:
    """Extracts SQL code from markdown blocks or returns the raw text if no blocks are found."""
    # Find anything inside ```sql ... ``` or ``` ... ```
    match = re.search(r'```(?:sql)?\s*(.*?)\s*```', text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    
    # If no markdown blocks, return the whole thing minus surrounding whitespace
    return text.strip()

def generate_sql(nl_query: str, schema_context: str, pg_version: str, conn, attempt=1, last_error=None) -> str:
    if attempt > config.max_retries:
        logger.error(f"Gave up after {config.max_retries} tries.")
        raise ValueError(f"Couldn't generate working SQL. Last error: {last_error}")

    sys_prompt = get_prompt(schema_context, pg_version)
    user_prompt = f"Request: {nl_query}"
    
    # If the LLM failed the EXPLAIN check, inject the error so it fixes it.
    if last_error:
        user_prompt += f"\n\nFix this Postgres error from your last attempt:\n{last_error}"

    logger.info(f"Ollama {config.target_model} attempt {attempt}/{config.max_retries}")
    
    try:
        response = client.chat.completions.create(
            model=config.target_model,
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.0
        )
        raw = response.choices[0].message.content
        sql = strip_markdown(raw)
        
    except Exception as e:
        logger.error(f"API call failed: {e}")
        raise ValueError("Failed to reach LLM.")

    # 1. Reject destructive queries early
    if not is_select_only(sql):
        err = "Query has unsafe mutations or bad syntax. Stick to SELECT."
        logger.warning(err)
        return generate_sql(nl_query, schema_context, pg_version, conn, attempt + 1, err)

    # 2. Run EXPLAIN to check if Postgres actually accepts it
    try:
        return dry_run_query(sql, conn)
    except QueryValidationError as e:
        return generate_sql(nl_query, schema_context, pg_version, conn, attempt + 1, str(e))
