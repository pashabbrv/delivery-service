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


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "content"),
    [
        (503, b"Service unavailable"),
        (200, b"{invalid json"),
        (200, b'{"Valute":{"USD":{"Nominal":0,"Value":80}}}'),
        (200, b'{"Valute":{"USD":{"Nominal":1,"Value":-1}}}'),
    ],
)
async def test_cbr_rejects_bad_responses(status_code: int, content: bytes) -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(status_code, content=content)
        ),
    ) as http_client:
        client = CBRClient(http_client, "https://example.com")
        with pytest.raises(CBRAPIError):
            await client.get_usd_rub_rate()


@pytest.mark.asyncio
async def test_cbr_timeout_is_wrapped() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Request timed out", request=request)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(timeout_handler)
    ) as http_client:
        client = CBRClient(http_client, "https://example.com")
        with pytest.raises(CBRAPIError):
            await client.get_usd_rub_rate()
