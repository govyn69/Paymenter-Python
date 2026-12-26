"""Authentication tests."""

import time


def test_register_and_login(test_client):
    email = f"user{int(time.time())}@example.com"
    r = test_client.post(
        "/auth/register",
        data={"name": "Test User", "email": email, "password": "password123"},
        allow_redirects=False,
    )
    assert r.status_code == 302

    r = test_client.post(
        "/auth/login",
        data={"email": email, "password": "password123"},
        allow_redirects=False,
    )
    assert r.status_code == 302
    assert test_client.cookies.get("access_token") is not None


def test_login_invalid_credentials(test_client):
    r = test_client.post(
        "/auth/login",
        data={"email": "none@example.com", "password": "wrong"},
        allow_redirects=False,
    )
    assert r.status_code == 400


def test_logout(test_client):
    email = f"user{int(time.time())}@example.com"
    test_client.post(
        "/auth/register",
        data={"name": "Test User", "email": email, "password": "password123"},
    )
    test_client.post(
        "/auth/login", data={"email": email, "password": "password123"}
    )
    r = test_client.post("/auth/logout", allow_redirects=False)
    assert r.status_code == 302


def test_protected_route_requires_auth(test_client):
    r = test_client.get("/client/dashboard", allow_redirects=False)
    assert r.status_code in (302, 401)
