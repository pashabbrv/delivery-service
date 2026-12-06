from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from database import async_session_factory


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session
