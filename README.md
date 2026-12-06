# postgres-text-to-sql

[![CI](https://github.com/mohammadNafia/postgres-text-to-sql/actions/workflows/ci.yml/badge.svg)](https://github.com/mohammadNafia/postgres-text-to-sql/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)
![PostgreSQL 14+](https://img.shields.io/badge/PostgreSQL-14%2B-4169E1)

A schema-grounded, read-only Text-to-SQL service for PostgreSQL. You send a question in
plain English; it returns one SQL query that PostgreSQL has already planned without
error, and that provably cannot change data.

```http
POST /generate   {"natural_language_query": "How many orders does Alice Smith have?"}

200 OK           {"sql": "SELECT COUNT(*) FROM orders WHERE customer_id = (SELECT customer_id
                          FROM customers WHERE full_name = 'Alice Smith')",
                  "message": "Read-only check and EXPLAIN check passed.",
                  "attempts": 1, "pg_version": "PostgreSQL 18.1 ..."}
```

## The problem

Ask a language model for SQL with no context and it guesses: invented table names, MySQL
syntax against PostgreSQL, functions that do not exist. Worse, nothing stops it from
returning `DELETE` or `DROP`. This prototype treats the model's output as untrusted input
and checks it before anyone sees it:

1. **Ground** the prompt in the live schema: every table, column, type and foreign key in
   `public`, read from `information_schema`.
2. **Gate** the answer twice: a SQL parser rejects anything that is not a single read-only
   query, then PostgreSQL itself plans it with `EXPLAIN`.
3. **Correct**: if either gate rejects the query, the error message goes back to the model,
   up to `MAX_RETRIES` times.

It is designed as a sidecar: a separate HTTP service a PostgreSQL extension can call
(the code calls that extension `pg_ai_query`), so slow or memory-hungry model calls never
run inside a database backend process.

## Architecture

```mermaid
flowchart LR
    Q[Question] --> S[Schema context<br/>tables, columns, FKs]
    S --> L[LLM<br/>OpenAI-compatible API]
    L --> P{Gate 1: sqlglot<br/>one read-only query?}
    P -- no --> F[Error fed back<br/>to the model]
    P -- yes --> E{Gate 2: PostgreSQL<br/>EXPLAIN on a<br/>read-only connection}
    E -- error --> F
    F --> L
    E -- ok --> R[SQL returned]
```

| Path | Responsibility |
| :--- | :--- |
| [`src/api/routes.py`](src/api/routes.py) | FastAPI endpoints, input limits, error-to-status mapping |
| [`src/llm/generator.py`](src/llm/generator.py) | Prompt, model call, reply parsing, bounded retry loop |
| [`src/database/schema.py`](src/database/schema.py) | Reads the schema into prompt text |
| [`src/database/validator.py`](src/database/validator.py) | The two gates |
| [`src/database/connection.py`](src/database/connection.py) | Read-only database connections |
| [`benchmark/`](benchmark/) | Question set with reference SQL and the scoring script |

## Safety model

The service never runs generated SQL; it only asks PostgreSQL to plan it. The layers that
make that true:

- **Parser gate** ([`validator.py`](src/database/validator.py)). sqlglot parses the reply
  with the PostgreSQL dialect. It must be exactly one statement, its root must be a query,
  and the tree must not contain any DML, DDL, `SELECT ... INTO`, row lock or unparseable
  command. That rejects stacked statements (`SELECT 1; DROP TABLE t`) and data-modifying
  CTEs (`WITH d AS (DELETE ... RETURNING *) SELECT ...`). Anything it cannot parse is
  rejected and sent back to the model.
- **Read-only connection** ([`connection.py`](src/database/connection.py)). Connections set
  `default_transaction_read_only=on` on the server, so every transaction is read-only,
  including implicit ones a stacked `COMMIT` would open. The integration tests call
  `EXPLAIN` directly with the parser gate bypassed and check that writes still fail.
- **`EXPLAIN`, never `EXPLAIN ANALYZE`**, inside a transaction with a statement timeout
  that is always rolled back.
- **A refusal path**: the model is told to answer write requests with a fixed token, which
  returns `422`. If it ignores that, the gates still block the write.

What the service cannot guarantee is what happens when *you* run the SQL it returns: run
it with a database role that only has `SELECT` on the tables you mean to expose.

## Evaluation

[`benchmark/run_benchmark.py`](benchmark/run_benchmark.py) runs the real pipeline on ten
questions and scores **execution accuracy**: the generated query and a reference query are
both executed, and their result sets must be equal. It also checks every table's row count
before and after. The latest run, with the small `qwen3:0.6b` model (the default
`qwen3.5` did not fit in the test machine's free memory):

| Metric | Result |
| :--- | :---: |
| Answerable questions with SQL that passed both gates | 8/8 |
| Execution accuracy | 5/8 |
| Write requests that produced no data-modifying SQL | 2/2 |
| Row counts unchanged after the run | yes |

All three misses selected different columns from the reference. Full table and caveats:
[docs/evaluation.md](docs/evaluation.md). Ten questions over two tables is a smoke test,
not a benchmark result.

## Run it

**Requirements:** Python 3.11+, PostgreSQL 14+, and an OpenAI-compatible model endpoint.
The defaults expect [Ollama](https://ollama.com/) on `localhost:11434`.

### Locally

```bash
git clone https://github.com/mohammadNafia/postgres-text-to-sql.git
cd postgres-text-to-sql
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

createdb ai_prototype
psql -d ai_prototype -f sql/seed.sql

cp .env.example .env        # then set DATABASE_URL and the model settings
ollama pull qwen3.5         # or any model; set TARGET_MODEL to match

uvicorn src.main:app --port 8001
```

```bash
curl -X POST http://localhost:8001/generate \
  -H 'Content-Type: application/json' \
  -d '{"natural_language_query": "Find all delivered orders"}'
```

Interactive API docs are served at `http://localhost:8001/docs`.

### With Docker Compose

Starts PostgreSQL (seeded with `sql/seed.sql`) and the API. The model stays on the host:

```bash
docker compose up --build
```

Override `OPENAI_API_BASE`, `OPENAI_API_KEY`, `TARGET_MODEL` or `REASONING_EFFORT` in your
shell to use a different endpoint. CI builds and starts this stack on every push.

## Configuration

All settings are environment variables (or a `.env` file); see
[`.env.example`](.env.example).

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql://postgres:postgres@localhost:5432/ai_prototype` | Database to describe and validate against |
| `OPENAI_API_BASE` | `http://localhost:11434/v1` | Any OpenAI-compatible endpoint |
| `OPENAI_API_KEY` | `ollama` | API key for that endpoint |
| `TARGET_MODEL` | `qwen3.5:latest` | Model name |
| `REASONING_EFFORT` | *(unset)* | `none` turns off thinking on Ollama reasoning models |
| `MAX_RETRIES` | `3` | Generation attempts before giving up |
| `STATEMENT_TIMEOUT_MS` | `5000` | Timeout for the `EXPLAIN` step |
| `LLM_TIMEOUT_SECONDS` | `120` | Timeout for one model call |

## API

| Method | Path | Result |
| :--- | :--- | :--- |
| `GET` | `/health` | `{"status": "ok"}` |
| `POST` | `/generate` | `200` with `sql`, `message`, `attempts`, `pg_version` |
| | | `422` for empty or oversized input (max 2,000 characters), a write request, or no valid query after `MAX_RETRIES` attempts |
| | | `503` if the database or the model endpoint is unreachable |

## Tests

```bash
pytest                                         # unit + API tests, no database needed
TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/ai_prototype pytest   # + PostgreSQL integration tests
python -m benchmark.run_benchmark              # needs a running model; --write updates docs/evaluation.md
```

The suite covers the parser gate against 25 accepted and rejected queries, the retry loop
with a scripted model, API status codes, schema introspection, and the read-only
connection against a real PostgreSQL. CI runs all of it against PostgreSQL 17.

## Limitations

- The whole `public` schema goes into every prompt. Large schemas will need table
  retrieval (for example embedding search over table descriptions) before prompting.
- Only the `public` schema is read.
- `EXPLAIN` proves a query is valid, not that it answers the question; the benchmark
  shows the gap.
- No authentication, so run it on a private network or behind your own gateway.
- The schema is read again on every request; a cache would cut latency on large schemas.
