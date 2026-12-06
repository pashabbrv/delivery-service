from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from loguru import logger

from config import settings
from database import async_session_factory, engine
from resources import create_runtime_resources
from routing.parcel_types import router as parcel_types_router
from routing.parcels import router as parcels_router
from services.delivery_costs import DeliveryCostCalculationService


async def run_scheduled_calculation(
    service: DeliveryCostCalculationService,
) -> None:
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
)

app.include_router(parcels_router)
app.include_router(parcel_types_router)


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    return {"status": "ok"}
