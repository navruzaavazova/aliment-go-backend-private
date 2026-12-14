"""Формат ошибки `{detail: {code, message, …}}` (confirmation.md §5): пути полей без значений (nfr.md §2)."""

import httpx

from tests.support.contract import assert_conforms_response, assert_conforms_schema

SECRET = "piimark-error-value"


async def test_not_found(client: httpx.AsyncClient) -> None:
    response = await client.get("/no/such/path")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "not_found"
    assert_conforms_schema(response, "Error")


async def test_method_not_allowed(client: httpx.AsyncClient) -> None:
    response = await client.delete("/probe/ok")
    assert response.status_code == 405
    assert response.json()["detail"]["code"] == "method_not_allowed"
    assert "allow" in response.headers
    assert_conforms_schema(response, "Error")


async def test_validation_error_paths_without_values(client: httpx.AsyncClient) -> None:
    body = {"answers": [{"question_id": SECRET, "value": 1}, {"question_id": "q7_1", "value": SECRET}], "facts": {}}
    response = await client.post("/probe/validate", json=body)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "validation_error"
    assert detail["fields"] == ["answers.0.question_id", "answers.1.value"]
    assert SECRET not in response.text
    assert_conforms_response(response, "ValidationError")


async def test_invalid_json_body_has_no_fields(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/probe/validate",
        content=b'{"answers": [], "facts": {"x": ' + SECRET.encode(),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == {
        "code": "validation_error",
        "message": "Request validation failed",
        "fields": [],
    }
    assert SECRET not in response.text
    assert_conforms_response(response, "ValidationError")


async def test_missing_body_field(client: httpx.AsyncClient) -> None:
    response = await client.post("/probe/validate", json={"answers": []})
    assert response.status_code == 422
    assert response.json()["detail"]["fields"] == ["facts"]


async def test_unhandled_exception_is_500_without_message(client: httpx.AsyncClient) -> None:
    response = await client.get("/probe/boom", params={"marker": SECRET})
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "internal_error"
    assert SECRET not in response.text
    assert "date" in response.headers
    assert_conforms_schema(response, "Error")
