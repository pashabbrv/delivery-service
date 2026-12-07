import asyncio

from loguru import logger

from config import settings
from database import async_session_factory, engine
from logging_config import configure_logging
from resources import create_runtime_resources
from services.delivery_costs import DeliveryCostCalculationService


async def main() -> None:
    """Run the pending-delivery calculation independently of the scheduler."""
    configure_logging()
    try:
        async with create_runtime_resources() as resources:
            service = DeliveryCostCalculationService(
                session_factory=async_session_factory,
                exchange_rate_service=resources.exchange_rate_service,
                batch_size=settings.calculation_batch_size,
            )

            processed = await service.calculate_pending()

            logger.info(
                "Manual calculation completed: {} parcels",
                processed,
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
