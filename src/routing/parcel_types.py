from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from depends import get_db_session
from schemas.parcel_types import ParcelTypeRead
from services.parcel_types import ParcelTypeService

router = APIRouter(prefix="/parcel-types", tags=["parcel-types"])


@router.get("", response_model=list[ParcelTypeRead])
async def get_parcel_types(
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ParcelTypeRead]:
    """Return the supported parcel types and their database identifiers."""
    service = ParcelTypeService(db)
    parcel_types = await service.get_all()

    return [ParcelTypeRead.model_validate(parcel_type) for parcel_type in parcel_types]
