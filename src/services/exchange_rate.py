from decimal import Decimal, InvalidOperation

from loguru import logger
from redis.asyncio import Redis
from redis.exceptions import RedisError

from clients.cbr import CBRClient


class ExchangeRateService:
    """Read the exchange rate from Redis or fall back to the CBR client."""

    CACHE_KEY = "cbr:usd_rub"

    def __init__(
        self,
        cbr_client: CBRClient,
        redis_client: Redis,
        cache_ttl_seconds: int,
    ) -> None:
        self._cbr_client = cbr_client
        self._redis = redis_client
        self._cache_ttl_seconds = cache_ttl_seconds

    async def get_usd_rub_rate(self) -> Decimal:
        """Use a valid cached USD/RUB rate, otherwise fetch and cache it."""
        try:
            cached_value = await self._redis.get(self.CACHE_KEY)
        except RedisError as exc:
            logger.warning("Redis cache read failed: {}", exc)
        else:
            if cached_value is not None:
                try:
                    cached_rate = Decimal(str(cached_value))
                except (InvalidOperation, ValueError):
                    logger.warning("Invalid USD/RUB rate found in Redis")
                else:
                    if cached_rate.is_finite() and cached_rate > 0:
                        logger.debug("Using cached USD/RUB exchange rate")
                        return cached_rate

                    logger.warning(
                        "Invalid or non-positive USD/RUB rate found in Redis"
                    )

        rate = await self._cbr_client.get_usd_rub_rate()
        logger.debug("Fetched USD/RUB rate from CBR")

        try:
            await self._redis.set(
                self.CACHE_KEY,
                str(rate),
                ex=self._cache_ttl_seconds,
            )
        except RedisError as exc:
            logger.warning("Redis cache write failed: {}", exc)

        return rate
