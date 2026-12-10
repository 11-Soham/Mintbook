"""Authentication, signup and login lockout tests."""

from tests.helpers import (
    account_for,
    get_token,
    login,
    logout,
    signup,
    transaction_count,
    user_for,
)


def test_signup_creates_account_and_welcome_bonus(app, client):
    response = signup(client, full_name="Asha Rao", email="asha@example.com")
    assert response.status_code == 302

    account = account_for(app, "asha@example.com")
    assert len(account["account_number"]) == 12
    assert account["account_number"].isdigit()
    assert account["balance_minor"] == 100_000
    assert transaction_count(app, account["id"]) == 1

    response = client.get("/dashboard")
    text = response.get_data(as_text=True)
    assert "₹1,000.00" in text
    assert "Welcome bonus" in text


def test_duplicate_email_is_case_insensitive(app, client):
    signup(client, full_name="First User", email="hello@example.com")
    other_client = app.test_client()
    response = signup(
        other_client, full_name="Second User", email="HELLO@example.com"
    )

    assert response.status_code == 200
    assert "already registered" in response.get_data(as_text=True)
    # Still just one account with that email.
    user = user_for(app, "hello@example.com")
    assert user["full_name"] == "First User"


def test_login_and_logout(app, client):
    signup(client, email="login@example.com")
    logout_response = logout(client)
    assert logout_response.status_code == 302

    failed = login(client, email="login@example.com", password="wrongpass1")
    assert failed.status_code == 200
    assert "incorrect" in failed.get_data(as_text=True)

    success = login(client, email="LOGIN@example.com")
    assert success.status_code == 302
    assert success.headers["Location"].endswith("/dashboard")
    assert client.get("/dashboard").status_code == 200


def test_login_locks_after_five_failed_attempts(app, client):
    signup(client, email="locked@example.com")
    logout(client)
    token = get_token(client, "/login")

    for attempt in range(5):
        response = client.post(
            "/login",
            data={
                "email": "locked@example.com",
                "password": "not-the-password1",
                "_csrf_token": token,
            },
        )
        assert response.status_code == 200

    user = user_for(app, "locked@example.com")
    assert user["locked_until"] is not None

    response = login(client, email="locked@example.com")
    assert "Too many failed attempts" in response.get_data(as_text=True)
    assert client.get("/dashboard").headers["Location"].endswith("/login")


def test_dashboard_requires_login(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_post_without_csrf_token_is_rejected(app, client):
    signup(client, email="csrf@example.com")
    with app.app_context():
        account = account_for(app, "csrf@example.com")

    response = client.post(
        "/deposit", data={"amount": "100.00", "note": "No token"}
    )
    assert response.status_code == 302
    with app.app_context():
        assert account_for(app, "csrf@example.com")["balance_minor"] == account[
            "balance_minor"
        ]
