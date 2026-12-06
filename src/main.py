from fastapi import FastAPI

from src.api.routes import router
from src.config import load_config

app = FastAPI(
    title="pg_ai_query sidecar",
    description="Schema-grounded, read-only natural-language-to-SQL service for PostgreSQL.",
    version="1.1.0",
)

app.include_router(router)

if __name__ == "__main__":
    import uvicorn

    config = load_config()
    uvicorn.run(app, host=config.app_host, port=config.app_port)
