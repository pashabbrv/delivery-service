from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from redis.asyncio import Redis

from clients.cbr import CBRClient
from config import settings
from services.exchange_rate import ExchangeRateService


@dataclass(slots=True)
class RuntimeResources:
    redis_client: Redis
    http_client: httpx.AsyncClient
    exchange_rate_service: ExchangeRateService


@asynccontextmanager
async def create_runtime_resources() -> AsyncIterator[RuntimeResources]:
    """Open and close the shared Redis and HTTP connections."""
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

        exchange_rate_service = ExchangeRateService(
            cbr_client=cbr_client,
            redis_client=redis_client,
            cache_ttl_seconds=settings.cbr_cache_ttl_seconds,
        )

        yield RuntimeResources(
            redis_client=redis_client,
            http_client=http_client,
            exchange_rate_service=exchange_rate_service,
        )

    finally:
        await http_client.aclose()
        await redis_client.aclose()
