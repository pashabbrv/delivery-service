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
