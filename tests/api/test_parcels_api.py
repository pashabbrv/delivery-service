from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import UUID

import httpx
import pytest

from app import app
from config import settings
from depends import get_db_session
from models import Parcel, ParcelType
from services.parcels import ParcelService, ParcelTypeNotFoundError


def make_parcel(parcel_id: int = 1, type_id: int = 1) -> Parcel:
    return Parcel(
        id=parcel_id,
        session_id="test-session",
        name="Test parcel",
        weight=Decimal("1.250"),
        type_id=type_id,
        declared_value_usd=Decimal("100.00"),
        delivery_cost_rub=None,
        created_at=datetime.now(UTC),
        calculated_at=None,
        parcel_type=ParcelType(
            id=type_id,
            name={1: "Одежда", 2: "Электроника", 3: "Разное"}[type_id],
        ),
    )


@pytest.fixture
def service_mock(monkeypatch: pytest.MonkeyPatch):
    service = AsyncMock(spec=ParcelService)
    service.create.return_value = make_parcel()
    service.get_by_id.return_value = None
    service.get_list.return_value = ([], 0)

    async def unused_db_session():
        yield None

    app.dependency_overrides[get_db_session] = unused_db_session
    monkeypatch.setattr("routing.parcels.ParcelService", lambda db: service)

    try:
        yield service
    finally:
        app.dependency_overrides.pop(get_db_session, None)


def parcel_data(type_id: int = 1) -> dict:
    return {
        "name": "Test parcel",
        "weight": "1.250",
        "type_id": type_id,
        "declared_value_usd": "100.00",
    }


@pytest.mark.asyncio
async def test_session_ids_are_distinct_and_persist(service_mock: AsyncMock) -> None:
    async with (
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client_a,
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client_b,
    ):
        first_a = await client_a.post("/parcels", json=parcel_data())
        second_a = await client_a.post("/parcels", json=parcel_data())
        first_b = await client_b.post("/parcels", json=parcel_data(2))

    assert [first_a.status_code, second_a.status_code, first_b.status_code] == [
        201,
        201,
        201,
    ]
    assert "httponly" in first_a.headers["set-cookie"].lower()

    sessions = [call.args[0] for call in service_mock.create.await_args_list]
    assert len(sessions) == 3
    assert sessions[0] == sessions[1]
    assert sessions[0] != sessions[2]
    assert all(str(UUID(session_id)) == session_id for session_id in sessions)


@pytest.mark.asyncio
async def test_create_passes_validated_payload_to_service(
    service_mock: AsyncMock,
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post("/parcels", json=parcel_data())

    assert response.status_code == 201
    assert response.json() == {"parcel_id": 1}
    service_mock.create.assert_awaited_once()
    session_id, payload = service_mock.create.await_args.args
    assert str(UUID(session_id)) == session_id
    assert payload.name == "Test parcel"
    assert payload.weight == Decimal("1.250")
    assert payload.type_id == 1
    assert payload.declared_value_usd == Decimal("100.00")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "changes",
    [
        {"name": ""},
        {"name": "   "},
        {"weight": "-1"},
        {"weight": "0"},
        {"type_id": 0},
        {"declared_value_usd": "-100"},
    ],
)
async def test_invalid_parcel(
    service_mock: AsyncMock,
    changes: dict,
) -> None:
    data = parcel_data()
    data.update(changes)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post("/parcels", json=data)

    assert response.status_code == 422
    assert response.json()["error"]
    service_mock.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_unknown_parcel_type(service_mock: AsyncMock) -> None:
    service_mock.create.side_effect = ParcelTypeNotFoundError()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post("/parcels", json=parcel_data(999))

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Parcel type not found",
    }
    service_mock.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_forwards_pagination_and_filters(service_mock: AsyncMock) -> None:
    service_mock.get_list.return_value = ([make_parcel(parcel_id=7)], 3)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/parcels", params={"type_id": 1, "limit": 1, "offset": 1}
        )
        service_mock.get_list.assert_awaited_once()
        session_id, params = service_mock.get_list.await_args.args

        assert response.status_code == 200
        assert response.json()["total"] == 3
        assert response.json()["limit"] == 1
        assert response.json()["offset"] == 1
        assert [item["id"] for item in response.json()["items"]] == [7]
        assert response.json()["items"][0]["parcel_type"]["name"] == "Одежда"
        assert str(UUID(session_id)) == session_id
        assert params.type_id == 1
        assert params.limit == 1
        assert params.offset == 1
        assert params.is_calculated is None

        service_mock.get_list.reset_mock()
        service_mock.get_list.return_value = ([], 0)
        response = await client.get("/parcels", params={"is_calculated": True})

    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["items"] == []
    service_mock.get_list.assert_awaited_once()
    next_session_id, next_params = service_mock.get_list.await_args.args
    assert next_session_id == session_id
    assert next_params.is_calculated is True
    assert next_params.type_id is None


@pytest.mark.asyncio
async def test_read_existing_parcel(service_mock: AsyncMock) -> None:
    service_mock.get_by_id.return_value = make_parcel(parcel_id=42, type_id=2)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/parcels/42")

    assert response.status_code == 200
    assert response.json()["id"] == 42
    assert response.json()["parcel_type"]["name"] == "Электроника"
    assert response.json()["delivery_cost_rub"] == "Не рассчитано"
    service_mock.get_by_id.assert_awaited_once()
    parcel_id, session_id = service_mock.get_by_id.await_args.args
    assert parcel_id == 42
    assert str(UUID(session_id)) == session_id


@pytest.mark.asyncio
async def test_unknown_parcel(service_mock: AsyncMock) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/parcels/999999")

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Parcel not found",
    }
    service_mock.get_by_id.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("changes", "expected_status"),
    [
        ({"name": "x" * 255}, 201),
        ({"name": "x" * 256}, 422),
        ({"weight": "0.001"}, 201),
        ({"weight": "0.0001"}, 422),
        ({"weight": "9999999.999"}, 201),
        ({"weight": "10000000.000"}, 422),
        ({"declared_value_usd": "0"}, 201),
        ({"declared_value_usd": "9999999999.99"}, 201),
        ({"declared_value_usd": "10000000000.00"}, 422),
        ({"declared_value_usd": "0.001"}, 422),
        ({"type_id": "invalid"}, 422),
    ],
)
async def test_parcel_field_boundaries(
    service_mock: AsyncMock,
    changes: dict,
    expected_status: int,
) -> None:
    data = parcel_data()
    data.update(changes)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post("/parcels", json=data)

    assert response.status_code == expected_status
    if expected_status == 422:
        assert response.json()["error"]
        service_mock.create.assert_not_awaited()
    else:
        assert response.json()["parcel_id"] > 0
        service_mock.create.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "missing_field",
    ["name", "weight", "type_id", "declared_value_usd"],
)
async def test_required_parcel_fields(
    service_mock: AsyncMock,
    missing_field: str,
) -> None:
    data = parcel_data()
    del data[missing_field]

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post("/parcels", json=data)

    assert response.status_code == 422
    assert any(
        item["field"] == f"body.{missing_field}"
        for item in response.json()["error"]["details"]
    )
    service_mock.create.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("params", "expected_status"),
    [
        ({"limit": 100, "offset": 0}, 200),
        ({"limit": 101}, 422),
        ({"limit": 0}, 422),
        ({"limit": "abc"}, 422),
        ({"offset": -1}, 422),
        ({"type_id": 0}, 422),
        ({"is_calculated": "not-a-boolean"}, 422),
    ],
)
async def test_list_parameter_boundaries(
    service_mock: AsyncMock,
    params: dict,
    expected_status: int,
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/parcels", params=params)

    assert response.status_code == expected_status
    if expected_status == 200:
        assert response.json()["limit"] == 100
        service_mock.get_list.assert_awaited_once()
    else:
        assert response.json()["error"]
        service_mock.get_list.assert_not_awaited()


@pytest.mark.asyncio
async def test_invalid_session_cookie_creates_a_new_session(
    service_mock: AsyncMock,
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        created = await client.post("/parcels", json=parcel_data())
        assert created.status_code == 201
        original_cookie = client.cookies.get(settings.session_cookie_name)
        assert original_cookie is not None

        client.cookies.set(
            settings.session_cookie_name, "not-a-uuid", domain="test.local", path="/"
        )
        response = await client.get("/parcels")

        assert response.status_code == 200
        assert response.json()["total"] == 0
        assert "httponly" in response.headers["set-cookie"].lower()

        replacement_cookie = client.cookies.get(settings.session_cookie_name)
        assert replacement_cookie is not None
        assert str(UUID(replacement_cookie)) == replacement_cookie
        assert replacement_cookie != original_cookie
        service_mock.get_list.assert_awaited_once()
        assert service_mock.get_list.await_args.args[0] == replacement_cookie


@pytest.mark.asyncio
async def test_invalid_json_and_http_method(service_mock: AsyncMock) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        malformed = await client.post(
            "/parcels",
            content=b'{"name":',
            headers={"Content-Type": "application/json"},
        )
        unsupported = await client.put("/parcels", json=parcel_data())
        invalid_id = await client.get("/parcels/not-an-integer")

    assert malformed.status_code == 422
    assert unsupported.status_code == 405
    assert invalid_id.status_code == 422
    assert all(
        response.json()["error"]["code"]
        for response in (malformed, unsupported, invalid_id)
    )
    service_mock.create.assert_not_awaited()
    service_mock.get_by_id.assert_not_awaited()


@pytest.mark.asyncio
async def test_unhandled_error_returns_json_in_non_debug_mode(
    service_mock: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(app, "debug", False)
    monkeypatch.setattr(app, "middleware_stack", None)
    service_mock.create.side_effect = RuntimeError("private detail")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        response = await client.post("/parcels", json=parcel_data())

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "INTERNAL_SERVER_ERROR", "message": "Internal server error"}
    }
    assert "private detail" not in response.text
