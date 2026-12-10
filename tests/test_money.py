"""Deposit and withdrawal rules."""

from tests.helpers import account_for, get_token, signup, transaction_count


def test_deposit_updates_balance_and_creates_transaction(app, client):
    signup(client, email="deposit@example.com")
    token = get_token(client, "/deposit")
    response = client.post(
        "/deposit",
        data={
            "amount": "2,500.75",
            "note": "Freelance payment",
            "_csrf_token": token,
        },
    )
    assert response.status_code == 302
    assert "/transactions/" in response.headers["Location"]

    account = account_for(app, "deposit@example.com")
    assert account["balance_minor"] == 350_075
    assert transaction_count(app, account["id"]) == 2

    receipt = client.get(response.headers["Location"])
    assert "Deposit" in receipt.get_data(as_text=True)
    assert "Freelance payment" in receipt.get_data(as_text=True)


def test_withdraw_more_than_balance_is_rejected(app, client):
    signup(client, email="overdraw@example.com")
    token = get_token(client, "/withdraw")
    response = client.post(
        "/withdraw",
        data={
            "amount": "5000",
            "category": "Food",
            "note": "Too much",
            "_csrf_token": token,
        },
    )

    assert response.status_code == 200
    assert "more than your available balance" in response.get_data(as_text=True)
    account = account_for(app, "overdraw@example.com")
    assert account["balance_minor"] == 100_000
    assert transaction_count(app, account["id"]) == 1


def test_withdraw_success_debits_balance(app, client):
    signup(client, email="withdraw@example.com")
    token = get_token(client, "/withdraw")
    response = client.post(
        "/withdraw",
        data={
            "amount": "250.25",
            "category": "Food",
            "note": "Dinner",
            "_csrf_token": token,
        },
    )
    assert response.status_code == 302

    account = account_for(app, "withdraw@example.com")
    assert account["balance_minor"] == 74_975
    text = client.get("/transactions").get_data(as_text=True)
    assert "Dinner" in text
    assert "Food" in text


def test_invalid_amounts_are_rejected(app, client):
    signup(client, email="invalid@example.com")
    token = get_token(client, "/deposit")

    for amount in ["0", "-10", "12.345", "9999999999", "1e3"]:
        response = client.post(
            "/deposit",
            data={"amount": amount, "_csrf_token": token},
        )
        assert response.status_code == 200, amount
        assert "amount" in response.get_data(as_text=True)

    account = account_for(app, "invalid@example.com")
    assert account["balance_minor"] == 100_000
