from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from models import Parcel
from repositories.parcels import ParcelRepository
from services.delivery_costs import DeliveryCostCalculationService
from services.exchange_rate import ExchangeRateService


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


def test_calculate_cost_rounds_half_up() -> None:
    cost = DeliveryCostCalculationService.calculate_cost(
        weight=Decimal("2.010"),
        declared_value_usd=Decimal("0.00"),
        usd_rub_rate=Decimal("1.00"),
    )

    assert cost == Decimal("1.01")


@pytest.mark.asyncio
async def test_calculates_pending_parcels(monkeypatch) -> None:
    parcels = [
        Parcel(
            session_id="session-1",
            name="Parcel 1",
            weight=Decimal("1.250"),
            type_id=1,
            declared_value_usd=Decimal("100.00"),
        ),
        Parcel(
            session_id="session-2",
            name="Parcel 2",
            weight=Decimal("2.000"),
            type_id=2,
            declared_value_usd=Decimal("50.00"),
        ),
    ]

    batches = [parcels, []]

    async def has_unprocessed(self) -> bool:
        return True

    async def get_unprocessed_batch(self, limit: int) -> list[Parcel]:
        assert limit == 2
        return batches.pop(0)

    monkeypatch.setattr(
        ParcelRepository,
        "has_unprocessed",
        has_unprocessed,
    )
    monkeypatch.setattr(
        ParcelRepository,
        "get_unprocessed_batch",
        get_unprocessed_batch,
    )

    sessions = []

    def create_session():
        session = FakeSession()
        sessions.append(session)
        return session

    exchange_rate_service = AsyncMock(spec=ExchangeRateService)
    exchange_rate_service.get_usd_rub_rate.return_value = Decimal("80")

    service = DeliveryCostCalculationService(
        session_factory=MagicMock(side_effect=create_session),
        exchange_rate_service=exchange_rate_service,
        batch_size=2,
    )

    processed = await service.calculate_pending()

    assert processed == 2
    assert parcels[0].delivery_cost_rub == Decimal("130.00")
    assert parcels[1].delivery_cost_rub == Decimal("120.00")

    assert parcels[0].calculated_at is not None
    assert parcels[1].calculated_at is not None

    assert sessions[1].commits == 1
    assert sessions[2].rollbacks == 1

    exchange_rate_service.get_usd_rub_rate.assert_awaited_once()
