from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models import Parcel


class ParcelRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        session_id: str,
        name: str,
        weight: Decimal,
        type_id: int,
        declared_value_usd: Decimal,
    ) -> Parcel:
        parcel = Parcel(
            session_id=session_id,
            name=name,
            weight=weight,
            type_id=type_id,
            declared_value_usd=declared_value_usd,
        )
        self.session.add(parcel)
        await self.session.flush()
        return parcel

    async def get_by_id(
        self,
        parcel_id: int,
        session_id: str,
    ) -> Parcel | None:
        query = (
            select(Parcel)
            .options(selectinload(Parcel.parcel_type))
            .where(
                Parcel.id == parcel_id,
                Parcel.session_id == session_id,
            )
        )
        return await self.session.scalar(query)

    async def get_list(
        self,
        session_id: str,
        limit: int,
        offset: int,
        type_id: int | None = None,
        is_calculated: bool | None = None,
    ) -> tuple[list[Parcel], int]:
        conditions = [Parcel.session_id == session_id]

        if type_id is not None:
            conditions.append(Parcel.type_id == type_id)

        if is_calculated is True:
            conditions.append(Parcel.delivery_cost_rub.is_not(None))
        elif is_calculated is False:
            conditions.append(Parcel.delivery_cost_rub.is_(None))

        query = (
            select(Parcel)
            .options(selectinload(Parcel.parcel_type))
            .where(*conditions)
            .order_by(Parcel.created_at.desc(), Parcel.id.desc())
            .limit(limit)
            .offset(offset)
        )

        result = await self.session.scalars(query)
        total = await self.session.scalar(
            select(func.count(Parcel.id)).where(*conditions)
        )

        return list(result.all()), total or 0
