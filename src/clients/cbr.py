from decimal import Decimal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class CBRAPIError(Exception):
    pass


class CBRCurrencyRate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    nominal: Decimal = Field(alias="Nominal", gt=0)
    value: Decimal = Field(alias="Value", gt=0)


class CBRDailyResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    valute: dict[str, CBRCurrencyRate] = Field(alias="Valute")


class CBRClient:
    """Fetch and validate the USD/RUB exchange rate from the CBR feed."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        api_url: str,
    ) -> None:
        self._http_client = http_client
        self._api_url = api_url

    async def get_usd_rub_rate(self) -> Decimal:
        """Return the rate per USD or raise CBRAPIError for invalid data."""
        try:
            response = await self._http_client.get(self._api_url)
            response.raise_for_status()
            data = CBRDailyResponse.model_validate_json(response.content)
        except (httpx.HTTPError, ValidationError) as exc:
            raise CBRAPIError("Failed to retrieve USD/RUB rate from CBR") from exc

        usd_rate = data.valute.get("USD")

        if usd_rate is None:
            raise CBRAPIError("USD rate is missing in CBR response")

        return usd_rate.value / usd_rate.nominal
