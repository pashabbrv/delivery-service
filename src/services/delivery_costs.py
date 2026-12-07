from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from models.parcels import DELIVERY_COST_PRECISION, DELIVERY_COST_SCALE
from repositories.parcels import ParcelRepository
from services.exchange_rate import ExchangeRateService

WEIGHT_COEFFICIENT = Decimal("0.5")
VALUE_COEFFICIENT = Decimal("0.01")
MONEY_QUANTUM = Decimal("0.01")
MAX_DELIVERY_COST_RUB = (
    Decimal(10) ** (DELIVERY_COST_PRECISION - DELIVERY_COST_SCALE) - MONEY_QUANTUM
)


class DeliveryCostCalculationService:
    """Calculate pending delivery costs in transaction-protected batches."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        exchange_rate_service: ExchangeRateService,
        batch_size: int,
    ) -> None:
        self._session_factory = session_factory
        self._exchange_rate_service = exchange_rate_service
        self._batch_size = batch_size

    @staticmethod
    def calculate_cost(
        weight: Decimal,
        declared_value_usd: Decimal,
        usd_rub_rate: Decimal,
    ) -> Decimal:
        """Apply the USD/RUB formula and round to two decimal places."""
        cost = (
            weight * WEIGHT_COEFFICIENT + declared_value_usd * VALUE_COEFFICIENT
        ) * usd_rub_rate

        if not cost.is_finite() or cost >= MAX_DELIVERY_COST_RUB + MONEY_QUANTUM / 2:
            raise OverflowError("Calculated delivery cost exceeds database precision")

        return cost.quantize(
            MONEY_QUANTUM,
            rounding=ROUND_HALF_UP,
        )

    async def calculate_pending(self) -> int:
        """Calculate unprocessed parcels once and return the processed count."""
        async with self._session_factory() as session:
            repository = ParcelRepository(session)
            has_pending = await repository.has_unprocessed()

        if not has_pending:
            logger.info("No unprocessed parcels found")
            return 0

        usd_rub_rate = await self._exchange_rate_service.get_usd_rub_rate()
        total_processed = 0

        while True:
            async with self._session_factory() as session:
                try:
                    repository = ParcelRepository(session)

                    parcels = await repository.get_unprocessed_batch(self._batch_size)

                    if not parcels:
                        await session.rollback()
                        break

                    calculated_at = datetime.now(UTC).replace(tzinfo=None)

                    for parcel in parcels:
                        parcel.delivery_cost_rub = self.calculate_cost(
                            weight=parcel.weight,
                            declared_value_usd=parcel.declared_value_usd,
                            usd_rub_rate=usd_rub_rate,
                        )
                        parcel.calculated_at = calculated_at

                    await session.commit()

                except Exception:
                    await session.rollback()
                    logger.exception("Failed to calculate delivery costs")
                    raise

            batch_count = len(parcels)
            total_processed += batch_count

            logger.info(
                "Calculated delivery costs for {} parcels",
                batch_count,
            )

        logger.info(
            "Delivery cost calculation completed. Total processed: {}",
            total_processed,
        )

        return total_processed
