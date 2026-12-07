from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from models import Parcel
from repositories.parcel_types import ParcelTypeRepository
from repositories.parcels import ParcelRepository
from schemas.parcels import ParcelCreate, ParcelListParams


class ParcelTypeNotFoundError(Exception):
    pass


class ParcelService:
    """Manage parcels within anonymous user sessions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.parcel_repository = ParcelRepository(session)
        self.parcel_type_repository = ParcelTypeRepository(session)

    async def create(
        self,
        session_id: str,
        data: ParcelCreate,
    ) -> Parcel:
        """Save a parcel and load its type; reject unknown type identifiers."""
        parcel_type = await self.parcel_type_repository.get_by_id(data.type_id)

        if parcel_type is None:
            raise ParcelTypeNotFoundError

        try:
            parcel = await self.parcel_repository.create(
                session_id=session_id,
                name=data.name,
                weight=data.weight,
                type_id=data.type_id,
                declared_value_usd=data.declared_value_usd,
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        created_parcel = await self.parcel_repository.get_by_id(
            parcel.id,
            session_id,
        )

        if created_parcel is None:
            raise RuntimeError("Created parcel could not be loaded")

        logger.info("Parcel registered: id={}, type_id={}", parcel.id, data.type_id)
        return created_parcel

    async def get_by_id(
        self,
        parcel_id: int,
        session_id: str,
    ) -> Parcel | None:
        """Return a parcel only if its session matches the requester."""
        return await self.parcel_repository.get_by_id(
            parcel_id,
            session_id,
        )

    async def get_list(
        self,
        session_id: str,
        params: ParcelListParams,
    ) -> tuple[list[Parcel], int]:
        """Return a filtered page and the total matching parcel count."""
        return await self.parcel_repository.get_list(
            session_id=session_id,
            limit=params.limit,
            offset=params.offset,
            type_id=params.type_id,
            is_calculated=params.is_calculated,
        )
