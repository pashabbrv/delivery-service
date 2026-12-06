from pydantic import BaseModel, ConfigDict


class ParcelTypeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
