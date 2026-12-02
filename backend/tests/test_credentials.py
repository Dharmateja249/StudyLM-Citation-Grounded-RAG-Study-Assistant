import pytest
from httpx import AsyncClient
from app.models import User

@pytest.mark.asyncio
async def test_credentials_flow_e2e(async_client: AsyncClient, user_a: User, user_a_token: str):
    headers = {"Authorization": f"Bearer {user_a_token}"}

    # 1. Initial user has no credentials
    me_res = await async_client.get("/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["has_credentials"] is False
    assert me_res.json()["username"] is None

    # 2. Set credentials
    cred_res = await async_client.post(
        "/auth/set-credentials",
        json={"username": "alice_scholar_42", "password": "supersecretpassword123"},
        headers=headers,
    )
    assert cred_res.status_code == 200
    cred_data = cred_res.json()
    assert cred_data["username"] == "alice_scholar_42"
    assert cred_data["has_credentials"] is True

    # 3. Direct login with username
    login_res1 = await async_client.post(
        "/auth/login",
        json={"identifier": "alice_scholar_42", "password": "supersecretpassword123"},
    )
    assert login_res1.status_code == 200
    login_data1 = login_res1.json()
    assert login_data1["access_token"] is not None
    assert login_data1["user"]["username"] == "alice_scholar_42"
    assert login_data1["user"]["id"] == user_a.id

    # 4. Direct login with email
    login_res2 = await async_client.post(
        "/auth/login",
        json={"identifier": user_a.email, "password": "supersecretpassword123"},
    )
    assert login_res2.status_code == 200
    assert login_res2.json()["user"]["id"] == user_a.id

    # 5. Invalid password fails with 401
    login_bad_pw = await async_client.post(
        "/auth/login",
        json={"identifier": "alice_scholar_42", "password": "wrongpassword"},
    )
    assert login_bad_pw.status_code == 401

    # 6. Invalid username fails with 401
    login_bad_user = await async_client.post(
        "/auth/login",
        json={"identifier": "nonexistent_user", "password": "supersecretpassword123"},
    )
    assert login_bad_user.status_code == 401

    # 7. Setting invalid username (too short or special chars) fails with 400
    bad_cred = await async_client.post(
        "/auth/set-credentials",
        json={"username": "a!", "password": "supersecretpassword123"},
        headers=headers,
    )
    assert bad_cred.status_code == 400
