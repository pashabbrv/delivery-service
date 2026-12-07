import httpx
import pytest
from loguru import logger
from starlette.requests import Request

from app import app
from errors import handle_unexpected_error


@pytest.mark.asyncio
async def test_validation_error_has_normalized_fields() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/parcels",
            json={"name": "x", "weight": "-1", "type_id": 0},
        )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == "Request validation failed"
    assert {issue["field"] for issue in error["details"]} >= {
        "body.weight",
        "body.type_id",
        "body.declared_value_usd",
    }
    assert all(set(issue) == {"field", "message", "type"} for issue in error["details"])
    assert "input" not in response.text


@pytest.mark.asyncio
async def test_http_errors_preserve_status_and_allow_header() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        missing = await client.get("/nonexistent")
        unsupported = await client.put("/parcels")

    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"
    assert unsupported.status_code == 405
    assert unsupported.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert "allow" in unsupported.headers


@pytest.mark.asyncio
async def test_openapi_documents_custom_validation_response() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert schema["paths"]["/parcels"]["post"]["responses"]["422"]["content"][
        "application/json"
    ]["schema"]["$ref"].endswith("/ErrorResponse")


@pytest.mark.asyncio
async def test_unexpected_error_logs_exception_traceback() -> None:
    captured = []
    sink_id = logger.add(captured.append, level="ERROR")

    try:
        request = Request(
            {"type": "http", "method": "GET", "path": "/parcels", "headers": []}
        )
        try:
            raise RuntimeError("Database connection failed")
        except RuntimeError as exc:
            response = await handle_unexpected_error(request, exc)

        assert response.status_code == 500
        assert b"INTERNAL_SERVER_ERROR" in response.body
        assert len(captured) == 1
        record = captured[0].record
        assert record["exception"] is not None
        assert record["exception"].type is RuntimeError
        assert record["exception"].value.args == ("Database connection failed",)
    finally:
        logger.remove(sink_id)
