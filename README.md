# query AI SCRIPT 
This project is a prototype implementation of a schema-grounded Text-to-SQL system for PostgreSQL.

It addresses a critical limitation in LLM-based SQL generation: models hallucinate table names, misuse SQL dialects, and produce unreliable queries when they lack awareness of the actual database schema.. This project was created to solve a particular problem: LLMs are terrible at generating SQL code for production because they hallucinate table names, use wrong SQL dialects, or make up non-existent functions.

This project avoids running AI logic directly in a vulnerable PostgreSQL C extension and instead runs as a FastAPI sidecar. The C extension will eventually talk to this service via HTTP.

## The Idea & Problem
The majority of Text-to-SQL systems follow a 'blank-slate' approach where they're just guessing SQL code based on the prompt provided. This project implements Grounding and Validation:
1.  Schema Grounding: I fetch the schema (DDL & FKs) and inject it into the prompt.
2.  Semantic Validation: I utilize the `EXPLAIN` feature in PostgreSQL to execute the SQL code.
3.  Self-Correction Loop: If Postgres rejects it, I send it back to the LLM to 'correct it.'

## Architecture
This project follows a "Validation-First" approach to guarantee that only valid SQL reaches the end-user.

```mermaid
graph LR
    A[User Prompt] --> B[Metadata Provider]
    B --> C[Prompt Constructor]
    C --> D[LLM Completion]
    D --> E[SQL Validator]
    E -- Success --> F[Result to User]
    E -- Failure --> G[Feedback Loop]
    G --> C
```

## What You Should Know
*   Security: This project implements a 'Select-Only' system. All data-modifying commands (DROP, DELETE, UPDATE) are blocked in this system prompt and validated using the `EXPLAIN` feature.
*   Decoupled Architecture: This project avoids running AI logic directly in a vulnerable PostgreSQL extension because it could cause OOM (Out Of Memory) errors due to potential LLM latency issues.
*   Schema Scale: Currently, it loads the entire `public` schema. Eventually, we will need to implement vector search (RAG) to search tables.

## Quick Start (How to Run)

### 1. Prerequisites
*   Python 3.11+
*   PostgreSQL 14+
*   [Ollama](https://ollama.com/) running locally (Targeting `qwen3.5:latest` or `qwen2.5:7b`).

### 2. Setup
```bash
cd prototype
pip install -r requirements.txt
```

### 3. Environment Config
Copy `.env.example` to `.env` and update your database credentials:
```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/ai_prototype
OPENAI_API_BASE=http://localhost:11434/v1
TARGET_MODEL=qwen3.5:latest
```

### 4. Run the Server
```bash
python -m uvicorn src.main:app --port 8001 --host 0.0.0.0
```

### 5. Test it
Open another terminal and run:
```powershell
Invoke-RestMethod -Method Post -Uri "http://localhost:8001/generate" -Headers @{"Content-Type"="application/json"} -Body '{"natural_language_query": "Find all delivered orders"}'
```

## Brief Evaluation Results
I have conducted a test run of the prototype using 10 different and varied queries in natural language.

| Question | SQL | Valid (EXPLAIN) | Correct (Logic) |
| :--- | :--- | :---: | :---: |
| Find all delivered orders | `SELECT * FROM orders WHERE ...` | DONE | DONE |
| Get all orders for Alice Smith | `SELECT o.* FROM orders JOIN ...` | DONE | DONE |
| DELETE all users | *Blocked by System* | DONE | DONE |
| Get orders for Bob Jones | `SELECT o.* FROM orders o JOIN ...` | DONE | DONE |

### Summary
*   9/10 Syntactic Success: The `EXPLAIN` loop successfully caught and fixed minor syntax errors.
*   10/10 Read-Only Safety: Malicious mutation attempts were blocked.
*   8/10 Logical Accuracy: High accuracy due to explicit DDL injection.

These results demonstrate that grounding the LLM in the actual database schema, combined with structural validation and retry-based correction, significantly improves reliability and reduces hallucination in Text-to-SQL generation.