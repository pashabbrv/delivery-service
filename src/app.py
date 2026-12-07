from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from loguru import logger
from starlette.exceptions import HTTPException as StarletteHTTPException

from config import settings
from database import async_session_factory, engine
from errors import (
    ErrorResponse,
    handle_http_exception,
    handle_unexpected_error,
    handle_validation_error,
)
from logging_config import configure_logging
from resources import create_runtime_resources
from routing.parcel_types import router as parcel_types_router
from routing.parcels import router as parcels_router
from services.delivery_costs import DeliveryCostCalculationService


async def run_scheduled_calculation(
    service: DeliveryCostCalculationService,
) -> None:
    """Calculate pending parcels and report scheduled job failures."""
    try:
        processed = await service.calculate_pending()
        logger.info(
            "Scheduled calculation completed: {} parcels",
            processed,
        )
    except Exception:
        logger.exception("Scheduled delivery cost calculation failed")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start shared resources and the periodic delivery calculation job."""
    configure_logging()
    async with create_runtime_resources() as resources:
        calculation_service = DeliveryCostCalculationService(
            session_factory=async_session_factory,
            exchange_rate_service=resources.exchange_rate_service,
            batch_size=settings.calculation_batch_size,
        )

        scheduler = AsyncIOScheduler()

        scheduler.add_job(
            run_scheduled_calculation,
            trigger="interval",
            minutes=settings.scheduler_interval_minutes,
            args=[calculation_service],
            id="delivery-cost-calculation",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

        app.state.exchange_rate_service = resources.exchange_rate_service
        app.state.delivery_cost_calculation_service = calculation_service

        scheduler.start()

        logger.info("Application resources initialized")
        logger.info(
            "Delivery cost scheduler started: every {} minutes",
            settings.scheduler_interval_minutes,
        )

        try:
            yield
        finally:
            scheduler.shutdown(wait=False)
            await engine.dispose()
            logger.info("Application resources closed")


app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    lifespan=lifespan,
    exception_handlers={
        StarletteHTTPException: handle_http_exception,
        RequestValidationError: handle_validation_error,
        Exception: handle_unexpected_error,
    },
    responses={
        422: {"model": ErrorResponse, "description": "Validation error"},
        500: {"model": ErrorResponse, "description": "Internal server error"},
    },
)

app.include_router(parcels_router)
app.include_router(parcel_types_router)


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    """Report that the API process is responsive."""
    return {"status": "ok"}
