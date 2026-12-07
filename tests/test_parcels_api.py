from datetime import UTC, datetime

import httpx
import pytest

from app import app
from depends import get_db_session
from models import Parcel, ParcelType
from schemas.parcels import ParcelCreate, ParcelListParams
from services.parcels import ParcelTypeNotFoundError


class FakeParcelService:
    def __init__(self) -> None:
        self.parcels: dict[int, Parcel] = {}
        self.next_id = 1

    async def create(self, session_id: str, data: ParcelCreate) -> Parcel:
        if data.type_id not in (1, 2, 3):
            raise ParcelTypeNotFoundError

        parcel = Parcel(
            id=self.next_id,
            session_id=session_id,
            name=data.name,
            weight=data.weight,
            type_id=data.type_id,
            declared_value_usd=data.declared_value_usd,
            delivery_cost_rub=None,
            created_at=datetime.now(UTC),
            calculated_at=None,
            parcel_type=ParcelType(
                id=data.type_id,
                name={1: "Одежда", 2: "Электроника", 3: "Разное"}[data.type_id],
            ),
        )

        self.parcels[self.next_id] = parcel
        self.next_id += 1
        return parcel

    async def get_by_id(
        self,
        parcel_id: int,
        session_id: str,
    ) -> Parcel | None:
        parcel = self.parcels.get(parcel_id)
        if parcel is None or parcel.session_id != session_id:
            return None
        return parcel

    async def get_list(
        self,
        session_id: str,
        params: ParcelListParams,
    ) -> tuple[list[Parcel], int]:
        parcels = [
            parcel
            for parcel in self.parcels.values()
            if parcel.session_id == session_id
        ]

        if params.type_id is not None:
            parcels = [parcel for parcel in parcels if parcel.type_id == params.type_id]

        if params.is_calculated is not None:
            parcels = [
                parcel
                for parcel in parcels
                if (parcel.delivery_cost_rub is not None) == params.is_calculated
            ]

        parcels.sort(key=lambda parcel: parcel.id, reverse=True)

        return parcels[params.offset : params.offset + params.limit], len(parcels)


@pytest.fixture
def fake_service(monkeypatch: pytest.MonkeyPatch):
    service = FakeParcelService()

    async def fake_db_session():
        yield None

    app.dependency_overrides[get_db_session] = fake_db_session
    monkeypatch.setattr("routing.parcels.ParcelService", lambda db: service)

    yield service

    app.dependency_overrides.pop(get_db_session, None)


def parcel_data(type_id: int = 1) -> dict:
    return {
        "name": "Test parcel",
        "weight": "1.250",
        "type_id": type_id,
        "declared_value_usd": "100.00",
    }


@pytest.mark.asyncio
async def test_session_isolation(fake_service: FakeParcelService) -> None:
    transport_a = httpx.ASGITransport(app=app)
    transport_b = httpx.ASGITransport(app=app)

    async with (
        httpx.AsyncClient(transport=transport_a, base_url="http://test") as a,
        httpx.AsyncClient(transport=transport_b, base_url="http://test") as b,
    ):
        created_a = await a.post("/parcels", json=parcel_data())
        created_b = await b.post("/parcels", json=parcel_data(2))

        assert created_a.status_code == 201
        assert created_b.status_code == 201

        id_a = created_a.json()["parcel_id"]
        id_b = created_b.json()["parcel_id"]

        assert id_a != id_b

        list_a = await a.get("/parcels")
        list_b = await b.get("/parcels")

        assert [p["id"] for p in list_a.json()["items"]] == [id_a]
        assert [p["id"] for p in list_b.json()["items"]] == [id_b]

        assert (await a.get(f"/parcels/{id_b}")).status_code == 404
        assert (await b.get(f"/parcels/{id_a}")).status_code == 404

        assert "httponly" in created_a.headers["set-cookie"].lower()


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
    fake_service: FakeParcelService,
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
    assert response.json()["detail"]


@pytest.mark.asyncio
async def test_unknown_parcel_type(fake_service: FakeParcelService) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post("/parcels", json=parcel_data(999))

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_pagination_and_filters(fake_service: FakeParcelService) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        for type_id in (1, 2, 1):
            response = await client.post("/parcels", json=parcel_data(type_id))
            assert response.status_code == 201

        response = await client.get(
            "/parcels",
            params={"type_id": 1, "limit": 1, "offset": 1},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total"] == 2
        assert len(data["items"]) == 1
        assert data["items"][0]["parcel_type"]["id"] == 1

        response = await client.get(
            "/parcels",
            params={"is_calculated": True},
        )
        assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_unknown_parcel(fake_service: FakeParcelService) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/parcels/999999")

    assert response.status_code == 404
