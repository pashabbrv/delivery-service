from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from depends import get_db_session, get_session_id
from errors import ErrorResponse
from schemas.parcels import (
    ParcelCreate,
    ParcelCreatedResponse,
    ParcelListParams,
    ParcelListResponse,
    ParcelRead,
)
from services.parcels import ParcelService, ParcelTypeNotFoundError

router = APIRouter(prefix="/parcels", tags=["parcels"])


@router.post(
    "",
    response_model=ParcelCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorResponse, "description": "Parcel type not found"}},
)
async def create_parcel(
    data: ParcelCreate,
    session_id: Annotated[str, Depends(get_session_id)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> ParcelCreatedResponse:
    """Register a validated parcel for the current anonymous session."""
    service = ParcelService(db)

    try:
        parcel = await service.create(session_id, data)
    except ParcelTypeNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parcel type not found",
        ) from exc

    return ParcelCreatedResponse(parcel_id=parcel.id)


@router.get("", response_model=ParcelListResponse)
async def get_parcels(
    params: Annotated[ParcelListParams, Depends()],
    session_id: Annotated[str, Depends(get_session_id)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> ParcelListResponse:
    """List the session parcels with pagination and optional filters."""
    service = ParcelService(db)
    items, total = await service.get_list(session_id, params)

    return ParcelListResponse(
        items=[ParcelRead.model_validate(item) for item in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.get(
    "/{parcel_id}",
    response_model=ParcelRead,
    responses={404: {"model": ErrorResponse, "description": "Parcel not found"}},
)
async def get_parcel(
    parcel_id: int,
    session_id: Annotated[str, Depends(get_session_id)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> ParcelRead:
    """Retrieve a parcel only when it belongs to the current session."""
    service = ParcelService(db)
    parcel = await service.get_by_id(parcel_id, session_id)

    if parcel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parcel not found",
        )

    return ParcelRead.model_validate(parcel)
