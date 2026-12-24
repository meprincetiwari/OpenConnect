from fastapi import FastAPI

from config.settings import settings
from core.gateway import gateway


app = FastAPI(
    title=settings.app_name,
    description="Universal Communication Gateway"
)


@app.get("/")
async def root():

    return {
        "application": settings.app_name,
        "status": "running",
        "environment": settings.app_env
    }


@app.get("/health")
async def health():

    return {
        "status": "healthy",
        "relay_enabled": settings.relay_enabled
    }


@app.get("/platforms")
async def platforms():

    return {
        "registered_adapters": gateway.platforms(),
        "live_connections_verified": False
    }
