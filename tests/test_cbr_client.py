from decimal import Decimal

import httpx
import pytest

from clients.cbr import CBRAPIError, CBRClient


@pytest.mark.asyncio
async def test_get_usd_rub_rate() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "Valute": {
                    "USD": {
                        "Nominal": 10,
                        "Value": 781.234,
                    }
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = CBRClient(http_client, "https://example.com")

        rate = await client.get_usd_rub_rate()

    assert rate == Decimal("78.1234")


@pytest.mark.asyncio
async def test_missing_usd_rate() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"Valute": {}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = CBRClient(http_client, "https://example.com")

        with pytest.raises(CBRAPIError):
            await client.get_usd_rub_rate()
