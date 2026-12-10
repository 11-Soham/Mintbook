"""Transfer form, review, limits and atomicity tests."""

import re
import secrets

import pytest

import app.models as models
from tests.helpers import account_for, get_token, signup, transaction_count

NONCE_RE = re.compile(r'name="nonce" value="([^"]+)"')
TOKEN_RE = re.compile(r'name="_csrf_token" value="([^"]+)"')


def make_recipient(app, sender_client, recipient_email="priya@example.com"):
    """Register a second member and return their account row."""
    recipient_client = app.test_client()
    signup(
        recipient_client,
        full_name="Priya Sharma",
        email=recipient_email,
    )
    return account_for(app, recipient_email)


def start_transfer(client, account_number, amount, note="", category="Other"):
    """Submit the first step of the transfer flow."""
    token = get_token(client, "/transfer")
    return client.post(
        "/transfer",
        data={
            "account_number": account_number,
            "amount": amount,
            "note": note,
            "category": category,
            "_csrf_token": token,
        },
    )


def review_fields(client):
    """Return the CSRF token and nonce from the review page."""
    response = client.get("/transfer/review")
    assert response.status_code == 200, "review page did not render"
    text = response.get_data(as_text=True)
    token = TOKEN_RE.search(text)
    nonce = NONCE_RE.search(text)
    assert token and nonce
    return token.group(1), nonce.group(1)


def confirm_transfer(client, password=None):
    """POST the review step, optionally with the account password."""
    token, nonce = review_fields(client)
    data = {"_csrf_token": token, "nonce": nonce}
    if password is not None:
        data["password"] = password
    return client.post("/transfer/review", data=data)


def test_transfer_success_moves_money_atomically(app, client):
    signup(client, full_name="Aarav Mehta", email="aarav@example.com")
    recipient = make_recipient(app, client)
    sender = account_for(app, "aarav@example.com")

    response = start_transfer(
        client, recipient["account_number"], "300.00", note="Dinner split"
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/transfer/review")

    response = confirm_transfer(client)
    assert response.status_code == 302
    assert "/transfer/success" in response.headers["Location"]

    sender_after = account_for(app, "aarav@example.com")
    recipient_after = account_for(app, "priya@example.com")
    assert sender_after["balance_minor"] == sender["balance_minor"] - 30_000
    assert recipient_after["balance_minor"] == 100_000 + 30_000
    assert transaction_count(app, sender["id"]) == 2
    assert transaction_count(app, recipient["id"]) == 2

    success = client.get(response.headers["Location"])
    assert success.status_code == 200
    text = success.get_data(as_text=True)
    assert "Transfer sent" in text
    assert "Priya Sharma" in text
    assert "₹300.00" in text


def test_transfer_to_self_is_blocked(app, client):
    signup(client, full_name="Aarav Mehta", email="self@example.com")
    account = account_for(app, "self@example.com")

    response = start_transfer(client, account["account_number"], "50.00")
    assert response.status_code == 200
    assert "transfer money to your own account" in response.get_data(
        as_text=True
    )
    assert account_for(app, "self@example.com")["balance_minor"] == 100_000


def test_transfer_above_balance_is_rejected(app, client):
    signup(client, full_name="Aarav Mehta", email="poor@example.com")
    recipient = make_recipient(app, client)
    sender = account_for(app, "poor@example.com")

    response = start_transfer(
        client, recipient["account_number"], "2000.00"
    )
    assert response.status_code == 302

    response = confirm_transfer(client)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/transfer")
    flash_page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "more than your available balance" in flash_page

    assert account_for(app, "poor@example.com")["balance_minor"] == 100_000
    assert account_for(app, "priya@example.com")["balance_minor"] == 100_000
    assert transaction_count(app, sender["id"]) == 1


def test_transfer_above_threshold_requires_password(app, client):
    signup(client, full_name="Aarav Mehta", email="secure@example.com")
    recipient = make_recipient(app, client)

    token = get_token(client, "/deposit")
    deposited = client.post(
        "/deposit",
        data={
            "amount": "15000.00",
            "note": "Savings top-up",
            "_csrf_token": token,
        },
    )
    assert deposited.status_code == 302

    amount = "10001.00"
    response = start_transfer(client, recipient["account_number"], amount)
    assert response.status_code == 302

    review = client.get("/transfer/review").get_data(as_text=True)
    assert "Confirm with your password" in review

    denied = confirm_transfer(client, password="wrong-password1")
    assert denied.status_code == 200
    assert "match. Try again." in denied.get_data(as_text=True)
    assert account_for(app, "secure@example.com")["balance_minor"] == 1_600_000

    success = confirm_transfer(client, password="Mintbook@123")
    assert success.status_code == 302
    assert "/transfer/success" in success.headers["Location"]
    assert account_for(app, "secure@example.com")["balance_minor"] == 599_900


def test_transfer_respects_daily_limit(app, client):
    signup(client, full_name="Aarav Mehta", email="limit@example.com")
    recipient = make_recipient(app, client)

    token = get_token(client, "/deposit")
    client.post(
        "/deposit",
        data={"amount": "60000.00", "_csrf_token": token},
    )

    first = start_transfer(client, recipient["account_number"], "40000.00")
    assert first.status_code == 302
    assert confirm_transfer(client, password="Mintbook@123").status_code == 302

    second = start_transfer(client, recipient["account_number"], "15000.00")
    assert second.status_code == 200
    text = second.get_data(as_text=True)
    assert "daily transfer limit" in text
    assert "₹10,000.00" in text

    assert account_for(app, "limit@example.com")["balance_minor"] == 2_100_000


def test_failed_ledger_write_rolls_back_both_balances(app, client, monkeypatch):
    signup(client, full_name="Aarav Mehta", email="atomic@example.com")
    recipient = make_recipient(app, client)
    sender = account_for(app, "atomic@example.com")

    assert start_transfer(
        client, recipient["account_number"], "250.00"
    ).status_code == 302

    original = models.insert_transaction

    def broken_insert(conn, account_id, **kwargs):
        if kwargs.get("kind") == "transfer_out":
            raise RuntimeError("simulated ledger failure")
        return original(conn, account_id, **kwargs)

    monkeypatch.setattr(models, "insert_transaction", broken_insert)

    with pytest.raises(RuntimeError):
        confirm_transfer(client)

    monkeypatch.setattr(models, "insert_transaction", original)

    assert account_for(app, "atomic@example.com")["balance_minor"] == 100_000
    assert account_for(app, "priya@example.com")["balance_minor"] == 100_000
    assert transaction_count(app, sender["id"]) == 1
    assert transaction_count(app, recipient["id"]) == 1


def test_transfer_review_requires_a_pending_transfer(client, app):
    signup(client, email="nopending@example.com")
    response = client.get("/transfer/review")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/transfer")

    redirect_page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "Start a new transfer" in redirect_page


def test_transfer_rejects_tampered_review_nonce(app, client):
    signup(client, full_name="Aarav Mehta", email="nonce@example.com")
    recipient = make_recipient(app, client)
    sender = account_for(app, "nonce@example.com")

    assert start_transfer(
        client, recipient["account_number"], "125.00"
    ).status_code == 302

    token = get_token(client, "/transfer/review")
    response = client.post(
        "/transfer/review",
        data={"_csrf_token": token, "nonce": secrets.token_urlsafe(16)},
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/transfer")
    assert account_for(app, "nonce@example.com")["balance_minor"] == 100_000
    assert transaction_count(app, sender["id"]) == 1
