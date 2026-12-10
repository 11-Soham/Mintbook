"""Small HTTP helpers shared by the test suite."""

import re

TOKEN_RE = re.compile(r'name="_csrf_token" value="([^"]+)"')
NONCE_RE = re.compile(r'name="nonce" value="([^"]+)"')


def get_token(client, path):
    """Fetch a page and return its CSRF token."""
    response = client.get(path)
    assert response.status_code == 200, f"GET {path} returned {response.status_code}"
    match = TOKEN_RE.search(response.get_data(as_text=True))
    assert match, f"no CSRF token found on {path}"
    return match.group(1)


def signup(client, full_name="Test User", email="test@example.com",
           password="Mintbook@123", phone=""):
    """Register through the real signup form."""
    token = get_token(client, "/signup")
    return client.post(
        "/signup",
        data={
            "full_name": full_name,
            "email": email,
            "phone": phone,
            "password": password,
            "confirm_password": password,
            "_csrf_token": token,
        },
    )


def login(client, email="test@example.com", password="Mintbook@123"):
    """Log in through the real login form."""
    token = get_token(client, "/login")
    return client.post(
        "/login",
        data={"email": email, "password": password, "_csrf_token": token},
    )


def logout(client):
    """Log out with a valid CSRF token."""
    token = get_token(client, "/dashboard")
    return client.post("/logout", data={"_csrf_token": token})


def account_for(app, email):
    """Return the account row for a user by email as a plain dict."""
    with app.app_context():
        from app.db import get_db

        row = get_db().execute(
            """
            SELECT a.*, u.full_name, u.email
            FROM accounts a JOIN users u ON u.id = a.user_id
            WHERE u.email = ?
            """,
            (email,),
        ).fetchone()
        assert row is not None, f"no account for {email}"
        return dict(row)


def user_for(app, email):
    """Return a user row as a plain dict."""
    with app.app_context():
        from app.db import get_db

        row = get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
        assert row is not None
        return dict(row)


def transaction_count(app, account_id):
    """Count ledger rows for an account."""
    with app.app_context():
        from app.db import get_db

        return get_db().execute(
            "SELECT COUNT(*) FROM transactions WHERE account_id = ?",
            (account_id,),
        ).fetchone()[0]
