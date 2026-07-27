"""API tests for the user/favorites endpoints (§8)."""

from httpx import AsyncClient


async def test_create_user(client: AsyncClient) -> None:
    resp = await client.post(
        "/v1/users",
        json={"telegram_id": 111, "username": "alice", "first_name": "Alice"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_create_user_is_idempotent(client: AsyncClient) -> None:
    await client.post("/v1/users", json={"telegram_id": 222})
    resp = await client.post("/v1/users", json={"telegram_id": 222, "username": "bob"})
    assert resp.status_code == 200


async def test_favorites_empty_initially(client: AsyncClient) -> None:
    resp = await client.get("/v1/users/333/favorites")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_add_and_list_favorite(client: AsyncClient) -> None:
    resp = await client.post("/v1/users/444/favorites", json={"icao": "KJFK"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["icao"] == "KJFK"
    assert "created_at" in body

    listed = await client.get("/v1/users/444/favorites")
    assert [f["icao"] for f in listed.json()] == ["KJFK"]


async def test_add_favorite_normalizes_lowercase(client: AsyncClient) -> None:
    resp = await client.post("/v1/users/555/favorites", json={"icao": "kjfk"})
    assert resp.status_code == 200
    assert resp.json()["icao"] == "KJFK"


async def test_add_favorite_invalid_icao_400(client: AsyncClient) -> None:
    resp = await client.post("/v1/users/666/favorites", json={"icao": "XX"})
    assert resp.status_code == 400
    assert "detail" in resp.json()


async def test_add_favorite_is_idempotent(client: AsyncClient) -> None:
    await client.post("/v1/users/777/favorites", json={"icao": "KJFK"})
    await client.post("/v1/users/777/favorites", json={"icao": "KJFK"})
    listed = await client.get("/v1/users/777/favorites")
    assert len(listed.json()) == 1


async def test_remove_favorite(client: AsyncClient) -> None:
    await client.post("/v1/users/888/favorites", json={"icao": "KJFK"})
    resp = await client.delete("/v1/users/888/favorites/KJFK")
    assert resp.status_code == 200
    assert resp.json() == {"status": "removed"}

    listed = await client.get("/v1/users/888/favorites")
    assert listed.json() == []


async def test_remove_favorite_absent_still_ok(client: AsyncClient) -> None:
    resp = await client.delete("/v1/users/999/favorites/KLAX")
    assert resp.status_code == 200
    assert resp.json() == {"status": "removed"}
