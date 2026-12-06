from fastapi import FastAPI

from config import settings
from routing.parcel_types import router as parcel_types_router
from routing.parcels import router as parcels_router

app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
)

app.include_router(parcels_router)
app.include_router(parcel_types_router)


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    return {"status": "ok"}
