from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.parcel_types import ParcelTypeRead


class ParcelCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=255)
    weight: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=3,
    )
    type_id: int = Field(gt=0)
    declared_value_usd: Decimal = Field(
        ge=0,
        max_digits=12,
        decimal_places=2,
    )


class ParcelCreatedResponse(BaseModel):
    parcel_id: int


class ParcelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    weight: Decimal
    parcel_type: ParcelTypeRead
    declared_value_usd: Decimal
    delivery_cost_rub: Decimal | Literal["Не рассчитано"]
    created_at: datetime
    calculated_at: datetime | None

    @field_validator("delivery_cost_rub", mode="before")
    @classmethod
    def set_not_calculated(
        cls,
        value: Decimal | None,
    ) -> Decimal | str:
        if value is None:
            return "Не рассчитано"
        return value


class ParcelListParams(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    type_id: int | None = Field(default=None, gt=0)
    is_calculated: bool | None = None


class ParcelListResponse(BaseModel):
    items: list[ParcelRead]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
