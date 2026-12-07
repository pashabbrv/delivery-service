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


def test_calculate_cost_supports_maximum_valid_parcel_values() -> None:
    cost = DeliveryCostCalculationService.calculate_cost(
        weight=Decimal("9999999.999"),
        declared_value_usd=Decimal("9999999999.99"),
        usd_rub_rate=Decimal("100"),
    )

    assert cost == Decimal("10499999999.94")


def test_calculate_cost_rejects_excessive_amount() -> None:
    with pytest.raises(OverflowError, match="database precision"):
        DeliveryCostCalculationService.calculate_cost(
            weight=Decimal("9999999.999"),
            declared_value_usd=Decimal("9999999999.99"),
            usd_rub_rate=Decimal("10000000000"),
        )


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


@pytest.mark.asyncio
async def test_empty_queue_does_not_call_exchange_rate(monkeypatch) -> None:
    async def has_unprocessed(self) -> bool:
        return False

    monkeypatch.setattr(ParcelRepository, "has_unprocessed", has_unprocessed)

    session = FakeSession()
    exchange_rate_service = AsyncMock(spec=ExchangeRateService)
    service = DeliveryCostCalculationService(
        session_factory=MagicMock(return_value=session),
        exchange_rate_service=exchange_rate_service,
        batch_size=10,
    )

    assert await service.calculate_pending() == 0
    exchange_rate_service.get_usd_rub_rate.assert_not_awaited()
    assert session.commits == 0


@pytest.mark.asyncio
async def test_exchange_rate_failure_keeps_parcels_pending(monkeypatch) -> None:
    from clients.cbr import CBRAPIError

    async def has_unprocessed(self) -> bool:
        return True

    async def get_unprocessed_batch(self, limit: int) -> list[Parcel]:
        pytest.fail("A failed exchange-rate fetch must not lock or edit parcels")

    monkeypatch.setattr(ParcelRepository, "has_unprocessed", has_unprocessed)
    monkeypatch.setattr(
        ParcelRepository, "get_unprocessed_batch", get_unprocessed_batch
    )

    session = FakeSession()
    exchange_rate_service = AsyncMock(spec=ExchangeRateService)
    exchange_rate_service.get_usd_rub_rate.side_effect = CBRAPIError("No exchange rate")

    service = DeliveryCostCalculationService(
        session_factory=MagicMock(return_value=session),
        exchange_rate_service=exchange_rate_service,
        batch_size=10,
    )

    with pytest.raises(CBRAPIError):
        await service.calculate_pending()

    assert session.commits == 0


@pytest.mark.asyncio
async def test_multiple_batches_and_repeated_run(monkeypatch) -> None:
    parcels = [
        Parcel(
            session_id="first",
            name="Item 1",
            weight=Decimal("1.000"),
            type_id=1,
            declared_value_usd=Decimal("100.00"),
        ),
        Parcel(
            session_id="second",
            name="Item 2",
            weight=Decimal("2.000"),
            type_id=2,
            declared_value_usd=Decimal("0.00"),
        ),
    ]

    async def has_unprocessed(self) -> bool:
        return any(parcel.delivery_cost_rub is None for parcel in parcels)

    async def get_unprocessed_batch(self, limit: int) -> list[Parcel]:
        assert limit == 1
        return [parcel for parcel in parcels if parcel.delivery_cost_rub is None][
            :limit
        ]

    monkeypatch.setattr(ParcelRepository, "has_unprocessed", has_unprocessed)
    monkeypatch.setattr(
        ParcelRepository, "get_unprocessed_batch", get_unprocessed_batch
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
        batch_size=1,
    )

    assert await service.calculate_pending() == 2
    assert [parcel.delivery_cost_rub for parcel in parcels] == [
        Decimal("120.00"),
        Decimal("80.00"),
    ]
    assert all(parcel.calculated_at is not None for parcel in parcels)
    assert sum(session.commits for session in sessions) == 2

    assert await service.calculate_pending() == 0
    exchange_rate_service.get_usd_rub_rate.assert_awaited_once()


@pytest.mark.asyncio
async def test_failed_commit_rolls_back_batch(monkeypatch) -> None:
    class FailingSession(FakeSession):
        async def commit(self) -> None:
            raise RuntimeError("Database write failed")

    async def has_unprocessed(self) -> bool:
        return True

    async def get_unprocessed_batch(self, limit: int) -> list[Parcel]:
        return [
            Parcel(
                session_id="first",
                name="Item",
                weight=Decimal("1.000"),
                type_id=1,
                declared_value_usd=Decimal("0.00"),
            )
        ]

    monkeypatch.setattr(ParcelRepository, "has_unprocessed", has_unprocessed)
    monkeypatch.setattr(
        ParcelRepository, "get_unprocessed_batch", get_unprocessed_batch
    )

    sessions = []

    def create_session():
        session = FailingSession()
        sessions.append(session)
        return session

    exchange_rate_service = AsyncMock(spec=ExchangeRateService)
    exchange_rate_service.get_usd_rub_rate.return_value = Decimal("80")
    service = DeliveryCostCalculationService(
        session_factory=MagicMock(side_effect=create_session),
        exchange_rate_service=exchange_rate_service,
        batch_size=1,
    )

    with pytest.raises(RuntimeError, match="Database write failed"):
        await service.calculate_pending()

    assert sessions[1].rollbacks == 1


@pytest.mark.asyncio
async def test_scheduler_does_not_crash_on_calculation_failure() -> None:
    from app import run_scheduled_calculation

    calculation_service = AsyncMock(spec=DeliveryCostCalculationService)
    calculation_service.calculate_pending.side_effect = RuntimeError("DB unavailable")

    await run_scheduled_calculation(calculation_service)

    calculation_service.calculate_pending.assert_awaited_once()
