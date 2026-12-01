from fastapi import FastAPI

from app.agente.router import router as agente_router
from app.core.config import get_settings
from app.interno.router import router as interno_router

settings = get_settings()

app = FastAPI(
    title=settings.API_TITLE,
    version=settings.API_VERSION,
    docs_url="/docs" if settings.is_dev else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.is_dev else None,
)

app.include_router(agente_router)
app.include_router(interno_router)


@app.get("/health")
def health_check() -> dict:
    return {"status": "ok", "version": settings.API_VERSION}
