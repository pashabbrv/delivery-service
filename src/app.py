from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from loguru import logger
from redis.asyncio import Redis

from clients.cbr import CBRClient
from config import settings
from routing.parcel_types import router as parcel_types_router
from routing.parcels import router as parcels_router
from services.exchange_rate import ExchangeRateService


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    redis_client = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
    )
    http_client = httpx.AsyncClient(
        timeout=settings.cbr_request_timeout_seconds,
    )

    try:
        await redis_client.ping()

        cbr_client = CBRClient(
            http_client=http_client,
            api_url=settings.cbr_api_url,
        )

        app.state.exchange_rate_service = ExchangeRateService(
            cbr_client=cbr_client,
            redis_client=redis_client,
            cache_ttl_seconds=settings.cbr_cache_ttl_seconds,
        )

        logger.info("Application resources initialized")

        yield

    finally:
        await http_client.aclose()
        await redis_client.aclose()

        logger.info("Application resources closed")


app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    lifespan=lifespan,
)

app.include_router(parcels_router)
app.include_router(parcel_types_router)


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    return {"status": "ok"}
