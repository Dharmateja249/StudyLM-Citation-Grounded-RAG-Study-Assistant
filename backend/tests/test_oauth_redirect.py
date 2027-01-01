from urllib.parse import parse_qs, urlsplit
from unittest.mock import AsyncMock

import httpx
import pytest
from app.routers import auth


@pytest.mark.asyncio
async def test_callback_cookie_and_state(async_client, monkeypatch):
    client = async_client
    login = "/auth/google/login"
    assert (await client.get(login, params={"redirect_uri": "https://example.org"})).status_code == 400
    start = await client.get(login, follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    callback = "/auth/callback/google"
    assert (await client.get(callback, params={"state": "wrong"})).status_code == 400
    monkeypatch.setattr(httpx.AsyncClient, "post", AsyncMock(return_value=httpx.Response(
        200, json={"id_token": "fixture"})))
    monkeypatch.setattr(auth, "verify_google_id_token", lambda *a, **kw: {
        "sub": "test-oauth", "email": "qa@example.org", "name": "Student"})
    result = await client.get(callback, params={"state": state, "code": "fixture"}, follow_redirects=False)
    assert result.headers["location"].endswith("/?oauth=complete")
    assert "HttpOnly" in result.headers["set-cookie"]
    assert (await client.get(callback, params={"state": state})).status_code == 400
    headers = {"Authorization": "Bearer cookie-session"}
    assert (await client.get("/auth/me")).status_code == 401
    assert (await client.get("/auth/me", headers=headers)).status_code == 200
    assert (await client.get("/auth/me", headers={**headers, "Origin": "https://example.org"})).status_code == 403
    assert (await client.request("POST", "/auth/logout", headers=headers)).status_code == 204
    assert (await client.get("/auth/me", headers=headers)).status_code == 401
