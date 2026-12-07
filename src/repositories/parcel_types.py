from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import ParcelType


class ParcelTypeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_all(self) -> list[ParcelType]:
        """Return parcel types ordered by identifier."""
        result = await self.session.scalars(select(ParcelType).order_by(ParcelType.id))
        return list(result.all())

    async def get_by_id(self, type_id: int) -> ParcelType | None:
        """Find a parcel type by primary key."""
        return await self.session.get(ParcelType, type_id)
