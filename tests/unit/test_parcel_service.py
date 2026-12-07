from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from models import ParcelType
from schemas.parcels import ParcelCreate
from services.parcels import ParcelService, ParcelTypeNotFoundError


def parcel_data() -> ParcelCreate:
    return ParcelCreate(
        name="Sample",
        weight=Decimal("1.000"),
        type_id=1,
        declared_value_usd=Decimal("10.00"),
    )


@pytest.mark.asyncio
async def test_unknown_type_does_not_insert_or_commit() -> None:
    session = AsyncMock(spec=AsyncSession)
    service = ParcelService(session)
    service.parcel_type_repository.get_by_id = AsyncMock(return_value=None)
    service.parcel_repository.create = AsyncMock()

    with pytest.raises(ParcelTypeNotFoundError):
        await service.create("session-1", parcel_data())

    service.parcel_repository.create.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_database_write_failure_rolls_back() -> None:
    session = AsyncMock(spec=AsyncSession)
    service = ParcelService(session)
    service.parcel_type_repository.get_by_id = AsyncMock(
        return_value=ParcelType(id=1, name="Одежда")
    )
    service.parcel_repository.create = AsyncMock(
        side_effect=RuntimeError("Database write failed")
    )

    with pytest.raises(RuntimeError, match="Database write failed"):
        await service.create("session-1", parcel_data())

    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()
