"""Billing and customer workflow tests."""

import time


def _admin_login(client):
    client.post(
        "/auth/login",
        data={"email": "admin@example.com", "password": "testadmin123"},
        allow_redirects=False,
    )


def _register_client(client):
    email = f"user{int(time.time()*1000)}@example.com"
    client.post(
        "/auth/register",
        data={"name": "Test User", "email": email, "password": "password123"},
        allow_redirects=False,
    )
    client.post(
        "/auth/login",
        data={"email": email, "password": "password123"},
        allow_redirects=False,
    )
    return email


def test_admin_create_product(test_client):
    _admin_login(test_client)
    slug = f"web-hosting-{int(time.time()*1000)}"
    r = test_client.post(
        "/admin/products/create",
        data={
            "name": "Web Hosting",
            "slug": slug,
            "description": "Hosting plan",
            "category_id": "",
            "is_recurring": "on",
            "is_active": "on",
        },
        allow_redirects=False,
    )
    assert r.status_code == 302


def test_client_create_order_and_invoice(test_client):
    _admin_login(test_client)
    slug = f"web-hosting-{int(time.time()*1000)}"
    test_client.post(
        "/admin/products/create",
        data={
            "name": "Web Hosting",
            "slug": slug,
            "description": "Hosting",
            "category_id": "",
            "is_recurring": "on",
            "is_active": "on",
        },
        allow_redirects=False,
    )
    test_client.post(
        "/admin/products/1/pricing",
        data={"name": "Monthly", "price": "10.00", "currency": "USD", "billing_cycle": "monthly"},
        allow_redirects=False,
    )
    _register_client(test_client)
    r = test_client.post(
        "/client/orders/create",
        data={"product_id": "1", "pricing_id": "1", "quantity": "1"},
        allow_redirects=False,
    )
    assert r.status_code == 302

    r = test_client.get("/client/invoices")
    assert r.status_code == 200
