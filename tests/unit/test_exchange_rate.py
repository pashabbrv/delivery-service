from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from clients.cbr import CBRClient
from services.exchange_rate import ExchangeRateService


@pytest.mark.asyncio
async def test_returns_cached_rate() -> None:
    redis_client = AsyncMock()
    redis_client.get.return_value = "78.1234"

    cbr_client = AsyncMock(spec=CBRClient)

    service = ExchangeRateService(
        cbr_client,
        redis_client,
        3600,
    )

    rate = await service.get_usd_rub_rate()

    assert rate == Decimal("78.1234")
    cbr_client.get_usd_rub_rate.assert_not_awaited()


@pytest.mark.asyncio
async def test_fetches_and_caches_rate() -> None:
    redis_client = AsyncMock()
    redis_client.get.return_value = None

    cbr_client = AsyncMock(spec=CBRClient)
    cbr_client.get_usd_rub_rate.return_value = Decimal("78.1234")

    service = ExchangeRateService(
        cbr_client,
        redis_client,
        3600,
    )

    rate = await service.get_usd_rub_rate()

    assert rate == Decimal("78.1234")

    redis_client.set.assert_awaited_once_with(
        "cbr:usd_rub",
        "78.1234",
        ex=3600,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cached_value",
    ["not-a-number", "0", "-12", "NaN", "Infinity"],
)
async def test_invalid_cache_falls_back_to_cbr(cached_value: str) -> None:
    redis_client = AsyncMock()
    redis_client.get.return_value = cached_value

    cbr_client = AsyncMock(spec=CBRClient)
    cbr_client.get_usd_rub_rate.return_value = Decimal("79.50")

    service = ExchangeRateService(cbr_client, redis_client, 3600)

    assert await service.get_usd_rub_rate() == Decimal("79.50")
    cbr_client.get_usd_rub_rate.assert_awaited_once()
    redis_client.set.assert_awaited_once_with("cbr:usd_rub", "79.50", ex=3600)


@pytest.mark.asyncio
async def test_redis_read_failure_does_not_block_cbr() -> None:
    from redis.exceptions import RedisError

    redis_client = AsyncMock()
    redis_client.get.side_effect = RedisError("Redis unavailable")

    cbr_client = AsyncMock(spec=CBRClient)
    cbr_client.get_usd_rub_rate.return_value = Decimal("80")

    service = ExchangeRateService(cbr_client, redis_client, 3600)

    assert await service.get_usd_rub_rate() == Decimal("80")
    cbr_client.get_usd_rub_rate.assert_awaited_once()


@pytest.mark.asyncio
async def test_redis_write_failure_does_not_block_cbr() -> None:
    from redis.exceptions import RedisError

    redis_client = AsyncMock()
    redis_client.get.return_value = None
    redis_client.set.side_effect = RedisError("Redis unavailable")

    cbr_client = AsyncMock(spec=CBRClient)
    cbr_client.get_usd_rub_rate.return_value = Decimal("80")

    service = ExchangeRateService(cbr_client, redis_client, 3600)

    assert await service.get_usd_rub_rate() == Decimal("80")
    redis_client.set.assert_awaited_once()


@pytest.mark.asyncio
async def test_cbr_failure_is_propagated_without_caching() -> None:
    from clients.cbr import CBRAPIError

    redis_client = AsyncMock()
    redis_client.get.return_value = None

    cbr_client = AsyncMock(spec=CBRClient)
    cbr_client.get_usd_rub_rate.side_effect = CBRAPIError("No valid exchange rate")

    service = ExchangeRateService(cbr_client, redis_client, 3600)

    with pytest.raises(CBRAPIError):
        await service.get_usd_rub_rate()

    redis_client.set.assert_not_awaited()
