from sqlalchemy.ext.asyncio import AsyncSession

from models import ParcelType
from repositories.parcel_types import ParcelTypeRepository


class ParcelTypeService:
    def __init__(self, session: AsyncSession) -> None:
        self.repository = ParcelTypeRepository(session)

    async def get_all(self) -> list[ParcelType]:
        """List all registered parcel types."""
        return await self.repository.get_all()
