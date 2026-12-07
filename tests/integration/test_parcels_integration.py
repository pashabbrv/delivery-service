import asyncio
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app import app
from config import settings
from depends import get_db_session
from models import Parcel


async def get_type_ids(client: httpx.AsyncClient) -> list[int]:
    response = await client.get("/parcel-types")
    assert response.status_code == 200
    types = response.json()
    assert {item["name"] for item in types} == {
        "Одежда",
        "Электроника",
        "Разное",
    }
    return [item["id"] for item in types]


def parcel_data(type_id: int) -> dict[str, object]:
    return {
        "name": "Test parcel",
        "weight": "1.250",
        "type_id": type_id,
        "declared_value_usd": "100.00",
    }


@pytest.fixture
async def db_client() -> AsyncIterator[
    tuple[httpx.AsyncClient, async_sessionmaker[AsyncSession]]
]:
    test_database = os.getenv("TEST_MYSQL_DATABASE")

    if test_database is None:
        pytest.skip("Integration tests run through Docker Compose")

    if (
        not test_database.endswith("_test")
        or settings.mysql_database != test_database
        or settings.mysql_host != "mysql_test"
    ):
        pytest.fail("Unsafe integration test database configuration")

    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_db_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    try:
        async with session_factory() as session:
            await session.execute(delete(Parcel))
            await session.commit()

        app.dependency_overrides[get_db_session] = override_db_session
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                yield client, session_factory
        finally:
            app.dependency_overrides.pop(get_db_session, None)
            async with session_factory() as session:
                await session.execute(delete(Parcel))
                await session.commit()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_create_and_read_real_parcel(db_client) -> None:
    client, _ = db_client
    type_ids = await get_type_ids(client)

    created = await client.post("/parcels", json=parcel_data(type_ids[0]))
    assert created.status_code == 201
    parcel_id = created.json()["parcel_id"]

    response = await client.get(f"/parcels/{parcel_id}")
    assert response.status_code == 200
    parcel = response.json()
    assert parcel["id"] == parcel_id
    assert parcel["name"] == "Test parcel"
    assert Decimal(parcel["weight"]) == Decimal("1.250")
    assert Decimal(parcel["declared_value_usd"]) == Decimal("100.00")
    assert parcel["parcel_type"]["id"] == type_ids[0]
    assert parcel["delivery_cost_rub"] == "Не рассчитано"
    assert parcel["calculated_at"] is None


@pytest.mark.asyncio
async def test_sessions_cannot_read_each_others_parcels(db_client) -> None:
    client_a, _ = db_client
    type_ids = await get_type_ids(client_a)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client_b:
        response_a = await client_a.post("/parcels", json=parcel_data(type_ids[0]))
        response_b = await client_b.post("/parcels", json=parcel_data(type_ids[1]))
        assert response_a.status_code == 201
        assert response_b.status_code == 201

        parcel_id_a = response_a.json()["parcel_id"]
        parcel_id_b = response_b.json()["parcel_id"]

        list_a = await client_a.get("/parcels")
        list_b = await client_b.get("/parcels")
        assert [item["id"] for item in list_a.json()["items"]] == [parcel_id_a]
        assert [item["id"] for item in list_b.json()["items"]] == [parcel_id_b]
        assert (await client_a.get(f"/parcels/{parcel_id_b}")).status_code == 404
        assert (await client_b.get(f"/parcels/{parcel_id_a}")).status_code == 404


@pytest.mark.asyncio
async def test_pagination_and_calculation_filters_in_mysql(db_client) -> None:
    client, session_factory = db_client
    type_ids = await get_type_ids(client)
    parcel_ids = []

    for type_id in (type_ids[0], type_ids[1], type_ids[0], type_ids[2]):
        response = await client.post("/parcels", json=parcel_data(type_id))
        assert response.status_code == 201
        parcel_ids.append(response.json()["parcel_id"])

    page = await client.get("/parcels", params={"limit": 2, "offset": 1})
    assert page.status_code == 200
    assert page.json()["total"] == 4
    assert [item["id"] for item in page.json()["items"]] == [
        parcel_ids[2],
        parcel_ids[1],
    ]

    async with session_factory() as session:
        await session.execute(
            update(Parcel)
            .where(Parcel.id == parcel_ids[0])
            .values(
                delivery_cost_rub=Decimal("12.34"),
                calculated_at=datetime.now(UTC).replace(tzinfo=None),
            )
        )
        await session.commit()

    calculated = await client.get("/parcels", params={"is_calculated": True})
    assert calculated.status_code == 200
    assert calculated.json()["total"] == 1
    assert calculated.json()["items"][0]["id"] == parcel_ids[0]
    assert Decimal(calculated.json()["items"][0]["delivery_cost_rub"]) == Decimal(
        "12.34"
    )

    uncalculated = await client.get(
        "/parcels",
        params={"type_id": type_ids[0], "is_calculated": False},
    )
    assert uncalculated.status_code == 200
    assert uncalculated.json()["total"] == 1
    assert uncalculated.json()["items"][0]["id"] == parcel_ids[2]


@pytest.mark.asyncio
async def test_validation_and_errors_with_real_database(db_client) -> None:
    client, _ = db_client
    type_ids = await get_type_ids(client)

    for changes in (
        {"name": "   "},
        {"weight": "0"},
        {"weight": "-1"},
        {"weight": "1.2345"},
        {"declared_value_usd": "-5"},
        {"type_id": 0},
    ):
        data = parcel_data(type_ids[0])
        data.update(changes)
        response = await client.post("/parcels", json=data)
        assert response.status_code == 422, changes
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    missing_type = await client.post("/parcels", json=parcel_data(999999))
    missing_parcel = await client.get("/parcels/999999999")
    invalid_list = await client.get("/parcels", params={"limit": 0})
    assert missing_type.status_code == 404
    assert missing_type.json()["error"]["code"] == "NOT_FOUND"
    assert missing_parcel.status_code == 404
    assert missing_parcel.json()["error"]["code"] == "NOT_FOUND"
    assert invalid_list.status_code == 422
    assert invalid_list.json()["error"]["code"] == "VALIDATION_ERROR"

    response = await client.get("/parcels")
    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_calculation_persists_to_mysql_and_is_idempotent(db_client) -> None:
    from unittest.mock import AsyncMock

    from services.delivery_costs import DeliveryCostCalculationService
    from services.exchange_rate import ExchangeRateService

    client, session_factory = db_client
    type_ids = await get_type_ids(client)

    created = await client.post("/parcels", json=parcel_data(type_ids[0]))
    assert created.status_code == 201
    parcel_id = created.json()["parcel_id"]

    exchange_rate_service = AsyncMock(spec=ExchangeRateService)
    exchange_rate_service.get_usd_rub_rate.return_value = Decimal("80")
    calculation_service = DeliveryCostCalculationService(
        session_factory=session_factory,
        exchange_rate_service=exchange_rate_service,
        batch_size=1,
    )

    assert await calculation_service.calculate_pending() == 1
    assert await calculation_service.calculate_pending() == 0
    exchange_rate_service.get_usd_rub_rate.assert_awaited_once()

    response = await client.get(f"/parcels/{parcel_id}")
    assert response.status_code == 200
    assert Decimal(response.json()["delivery_cost_rub"]) == Decimal("130.00")
    assert response.json()["calculated_at"] is not None


@pytest.mark.asyncio
async def test_large_valid_delivery_cost_persists_to_mysql(db_client) -> None:
    from unittest.mock import AsyncMock

    from services.delivery_costs import DeliveryCostCalculationService
    from services.exchange_rate import ExchangeRateService

    client, session_factory = db_client
    type_ids = await get_type_ids(client)
    data = parcel_data(type_ids[0])
    data.update(
        weight="9999999.999",
        declared_value_usd="9999999999.99",
    )

    created = await client.post("/parcels", json=data)
    assert created.status_code == 201

    exchange_rate_service = AsyncMock(spec=ExchangeRateService)
    exchange_rate_service.get_usd_rub_rate.return_value = Decimal("100")
    calculation_service = DeliveryCostCalculationService(
        session_factory=session_factory,
        exchange_rate_service=exchange_rate_service,
        batch_size=10,
    )

    assert await calculation_service.calculate_pending() == 1
    parcel = await client.get(f"/parcels/{created.json()['parcel_id']}")
    assert parcel.status_code == 200
    assert Decimal(parcel.json()["delivery_cost_rub"]) == Decimal("10499999999.94")


@pytest.mark.asyncio
async def test_authorization_header_does_not_enable_authentication(db_client) -> None:
    client_a, _ = db_client
    type_ids = await get_type_ids(client_a)

    created = await client_a.post(
        "/parcels",
        json=parcel_data(type_ids[0]),
        headers={"Authorization": "Basic Zm9vOmJhcg=="},
    )
    assert created.status_code == 201
    parcel_id = created.json()["parcel_id"]

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client_b:
        empty_list = await client_b.get(
            "/parcels", headers={"Authorization": "Bearer arbitrary-token"}
        )
        inaccessible = await client_b.get(
            f"/parcels/{parcel_id}", headers={"Authorization": "Bearer arbitrary-token"}
        )

    assert empty_list.status_code == 200
    assert empty_list.json()["total"] == 0
    assert inaccessible.status_code == 404
    assert (await client_a.get(f"/parcels/{parcel_id}")).status_code == 200


@pytest.mark.asyncio
async def test_concurrent_calculations_process_each_parcel_once(db_client) -> None:
    from unittest.mock import AsyncMock

    from services.delivery_costs import DeliveryCostCalculationService
    from services.exchange_rate import ExchangeRateService

    client, session_factory = db_client
    type_ids = await get_type_ids(client)

    parcel_ids = []
    for _ in range(3):
        created = await client.post("/parcels", json=parcel_data(type_ids[0]))
        assert created.status_code == 201
        parcel_ids.append(created.json()["parcel_id"])

    exchange_rate_service = AsyncMock(spec=ExchangeRateService)
    exchange_rate_service.get_usd_rub_rate.return_value = Decimal("80")
    calculation_service = DeliveryCostCalculationService(
        session_factory=session_factory,
        exchange_rate_service=exchange_rate_service,
        batch_size=1,
    )

    processed_counts = await asyncio.gather(
        calculation_service.calculate_pending(),
        calculation_service.calculate_pending(),
    )

    assert sum(processed_counts) == len(parcel_ids)
    for parcel_id in parcel_ids:
        response = await client.get(f"/parcels/{parcel_id}")
        assert response.status_code == 200
        assert Decimal(response.json()["delivery_cost_rub"]) == Decimal("130.00")
