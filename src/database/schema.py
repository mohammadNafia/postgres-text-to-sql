import logging

logger = logging.getLogger("pg_ai_query")

def fetch_pg_version(conn):
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT version();")
            version = cur.fetchone()[0]
            logger.info(f"Connected to: {version}")
            return version
    except Exception as e:
        logger.error(f"Error checking PG version: {e}")
        return "PostgreSQL (Unknown)"

def fetch_foreign_keys(conn):
    query = """
    SELECT
        tc.table_name, kcu.column_name,
        ccu.table_name AS foreign_table,
        ccu.column_name AS foreign_col
    FROM information_schema.table_constraints AS tc
    JOIN information_schema.key_column_usage AS kcu
        ON tc.constraint_name = kcu.constraint_name
       AND tc.constraint_schema = kcu.constraint_schema
    JOIN information_schema.constraint_column_usage AS ccu
        ON ccu.constraint_name = tc.constraint_name
       AND ccu.constraint_schema = tc.constraint_schema
    WHERE tc.constraint_type = 'FOREIGN KEY' AND tc.table_schema = 'public'
    ORDER BY tc.table_name, kcu.column_name;
    """
    try:
        with conn.cursor() as cur:
            cur.execute(query)
            return cur.fetchall()
    except Exception as e:
        logger.error(f"Error fetching foreign keys: {e}")
        return []

def build_schema_context(conn) -> str:
    """Render the public schema (columns, types, foreign keys) as prompt text."""
    logger.debug("Pulling schema from db...")
    
    col_query = """
    SELECT table_name, column_name, data_type 
    FROM information_schema.columns 
    WHERE table_schema = 'public'
    ORDER BY table_name, ordinal_position;
    """
    
    schema_map = {}
    try:
        with conn.cursor() as cur:
            cur.execute(col_query)
            for tbl, col, dtype in cur.fetchall():
                if tbl not in schema_map:
                    schema_map[tbl] = []
                schema_map[tbl].append(f"{col} ({dtype})")
    except Exception as e:
        logger.error(f"Schema pull failed: {e}")
        raise

    fks = fetch_foreign_keys(conn)

    out = "## Database Schema\n\n### Tables\n"
    for tbl, cols in schema_map.items():
        out += f"- **{tbl}**: {', '.join(cols)}\n"
        
    if fks:
        out += "\n### Foreign Keys\n"
        for t, c, ft, fc in fks:
            out += f"- {t}.{c} -> {ft}.{fc}\n"
            
    return out
