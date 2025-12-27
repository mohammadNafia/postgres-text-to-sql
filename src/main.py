from fastapi import FastAPI
from src.api.routes import router
from src.config import load_config

config = load_config()

app = FastAPI(
    title="pg_ai_query sidecar",
    description="Local LLM-to-SQL server.",
    version="1.0"
)

app.include_router(router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.app_host, port=config.app_port)
