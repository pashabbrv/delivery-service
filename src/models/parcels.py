from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base

DELIVERY_COST_PRECISION = 20
DELIVERY_COST_SCALE = 2


class ParcelType(Base):
    __tablename__ = "parcel_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
    )

    parcels: Mapped[list[Parcel]] = relationship(
        back_populates="parcel_type",
    )


class Parcel(Base):
    __tablename__ = "parcels"

    __table_args__ = (
        CheckConstraint(
            "weight > 0",
            name="ck_parcels_weight_positive",
        ),
        CheckConstraint(
            "declared_value_usd >= 0",
            name="ck_parcels_declared_value_non_negative",
        ),
        CheckConstraint(
            "delivery_cost_rub IS NULL OR delivery_cost_rub >= 0",
            name="ck_parcels_delivery_cost_non_negative",
        ),
        Index(
            "ix_parcels_session_created_at",
            "session_id",
            "created_at",
        ),
        Index(
            "ix_parcels_session_type_created_at",
            "session_id",
            "type_id",
            "created_at",
        ),
        Index(
            "ix_parcels_session_delivery_cost",
            "session_id",
            "delivery_cost_rub",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    session_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    weight: Mapped[Decimal] = mapped_column(
        Numeric(10, 3),
        nullable=False,
    )

    type_id: Mapped[int] = mapped_column(
        ForeignKey("parcel_types.id", ondelete="RESTRICT"),
        nullable=False,
    )

    declared_value_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    delivery_cost_rub: Mapped[Decimal | None] = mapped_column(
        Numeric(DELIVERY_COST_PRECISION, DELIVERY_COST_SCALE),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    calculated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    parcel_type: Mapped[ParcelType] = relationship(
        back_populates="parcels",
    )
