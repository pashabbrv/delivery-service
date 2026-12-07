from collections.abc import AsyncGenerator
from typing import cast
from uuid import UUID, uuid4

from fastapi import Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import async_session_factory
from services.exchange_rate import ExchangeRateService


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session scoped to the current request."""
    async with async_session_factory() as session:
        yield session


def get_session_id(request: Request, response: Response) -> str:
    """Read the anonymous session cookie or issue a new UUID cookie."""
    cookie_value = request.cookies.get(settings.session_cookie_name)

    try:
        session_id = str(UUID(cookie_value)) if cookie_value else None
    except ValueError:
        session_id = None

    if session_id is None:
        session_id = str(uuid4())

        response.set_cookie(
            key=settings.session_cookie_name,
            value=session_id,
            max_age=settings.session_ttl_seconds,
            httponly=True,
            secure=settings.app_env == "production",
            samesite="lax",
            path="/",
        )

    return session_id


def get_exchange_rate_service(request: Request) -> ExchangeRateService:
    return cast(
        ExchangeRateService,
        request.app.state.exchange_rate_service,
    )
