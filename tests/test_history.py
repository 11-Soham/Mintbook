"""History filters, pagination, exports, receipts and reports."""

from tests.helpers import get_token, signup

from app import models
from app.db import get_db


def seed_activity(app, email="history@example.com"):
    """Create a small realistic ledger and return the account row."""
    with app.app_context():
        row = get_db().execute(
            """
            SELECT a.* FROM accounts a JOIN users u ON u.id = a.user_id
            WHERE u.email = ?
            """,
            (email,),
        ).fetchone()
        assert row is not None
        account_id = row["id"]
        models.deposit_funds(account_id, 1_230_000, note="Pocket money alpha")
        models.withdraw_funds(
            account_id, 550_000, note="Coffee and cake", category="Food"
        )
        for index in range(12):
            models.deposit_funds(
                account_id, 100_000 + index * 1_000, note=f"Batch deposit {index:02d}"
            )
        return dict(row)


def test_history_filters_by_type_and_search(app, client):
    signup(client, full_name="History User", email="history@example.com")
    seed_activity(app)

    debits = client.get("/transactions?type=debit")
    assert debits.status_code == 200
    text = debits.get_data(as_text=True)
    assert "Coffee and cake" in text
    assert "Batch deposit 00" not in text
    assert "1 result" in text

    search = client.get("/transactions?q=Coffee")
    text = search.get_data(as_text=True)
    assert "Coffee and cake" in text
    assert "Pocket money alpha" not in text

    amounts = client.get("/transactions?min=5000&max=6000")
    text = amounts.get_data(as_text=True)
    assert "Coffee and cake" in text
    assert "Pocket money alpha" not in text

    credits = client.get("/transactions?type=credit&q=Pocket")
    text = credits.get_data(as_text=True)
    assert "Pocket money alpha" in text
    assert "Coffee and cake" not in text


def test_history_rejects_invalid_filter_values(app, client):
    signup(client, full_name="History User", email="history@example.com")

    response = client.get(
        "/transactions?date_from=not-a-date&min=abc&max=10.999"
    )
    assert response.status_code == 200
    text = response.get_data(as_text=True)
    assert "isn&#39;t a valid date" in text
    assert "Enter a valid amount" in text
    assert "Use up to 2 decimal places" in text

    backwards = client.get(
        "/transactions?date_from=2026-05-10&date_to=2026-05-01"
    )
    assert "End date must be on or after the start date" in backwards.get_data(
        as_text=True
    )


def test_history_paginates_fifteen_rows(app, client):
    signup(client, full_name="History User", email="history@example.com")
    seed_activity(app)

    first = client.get("/transactions")
    text = first.get_data(as_text=True)
    assert "15 results" in text
    assert "page=2" in text

    second = client.get("/transactions?page=2")
    text = second.get_data(as_text=True)
    assert "5 results" in text
    assert "page=1" in text

    clamped = client.get("/transactions?page=99", follow_redirects=True)
    assert clamped.status_code == 200
    assert "5 results" in clamped.get_data(as_text=True)


def test_csv_export_respects_filters(app, client):
    signup(client, full_name="History User", email="history@example.com")
    seed_activity(app)

    response = client.get("/transactions/export?q=Coffee")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert "attachment" in response.headers["Content-Disposition"]

    body = response.get_data(as_text=True)
    assert "Date,Reference,Description,Type,Category,Amount,Balance" in body
    assert "Coffee and cake" in body
    assert "Batch deposit" not in body
    assert "-5500.00" in body


def test_receipt_is_private_to_its_owner(app, client):
    signup(client, full_name="History User", email="history@example.com")
    account = seed_activity(app)

    with app.app_context():
        row = get_db().execute(
            "SELECT * FROM transactions WHERE account_id = ? AND note = ?",
            (account["id"], "Coffee and cake"),
        ).fetchone()
        reference = row["reference"]

    own = client.get(f"/transactions/{reference}")
    assert own.status_code == 200
    assert "Coffee and cake" in own.get_data(as_text=True)

    other = app.test_client()
    signup(other, full_name="Other User", email="other@example.com")
    assert other.get(f"/transactions/{reference}").status_code == 404


def test_statements_and_insights_render(app, client):
    signup(client, full_name="History User", email="history@example.com")
    seed_activity(app)

    statement = client.get("/statements")
    assert statement.status_code == 200
    text = statement.get_data(as_text=True)
    assert "Statement" in text
    assert "Opening balance" in text
    assert "Coffee and cake" in text

    fallback = client.get("/statements?month=2026-13")
    assert fallback.status_code == 200

    insights = client.get("/insights")
    assert insights.status_code == 200
    text = insights.get_data(as_text=True)
    assert "Food" in text
    assert "Coffee and cake" not in text  # insights aggregates, no ledger rows
    assert "Biggest category" in text


def test_notifications_can_be_marked_read(app, client):
    signup(client, full_name="History User", email="history@example.com")
    with app.app_context():
        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", ("history@example.com",)
        ).fetchone()
        assert models.unread_notification_count(user["id"]) == 1

    page = client.get("/notifications")
    assert page.status_code == 200
    assert "Welcome to Mintbook" in page.get_data(as_text=True)

    token = get_token(client, "/notifications")
    response = client.post(
        "/notifications/read", data={"_csrf_token": token}
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/notifications")

    with app.app_context():
        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", ("history@example.com",)
        ).fetchone()
        assert models.unread_notification_count(user["id"]) == 0
