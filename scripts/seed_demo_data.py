"""Seed two demo members, a realistic ledger and sample notifications.

Usage:
    python scripts/seed_demo_data.py
    python scripts/seed_demo_data.py --reset
"""

import argparse
import calendar
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from werkzeug.security import generate_password_hash  # noqa: E402

from app import create_app  # noqa: E402
from app import models  # noqa: E402
from app.db import get_db, transaction  # noqa: E402
from app.utils import decimal_to_minor  # noqa: E402

DEMO_PASSWORD = "Mintbook@123"
DEMO_USERS = [
    {
        "key": "aarav",
        "full_name": "Aarav Mehta",
        "email": "demo@mintbook.app",
        "phone": "+91 98200 11223",
    },
    {
        "key": "priya",
        "full_name": "Priya Sharma",
        "email": "priya@mintbook.app",
        "phone": "+91 98670 44556",
    },
]

now = datetime.now(timezone.utc)


def month_date(months_back, day, hour=10, minute=0):
    """Build a date in a recent month, skipping future dates."""
    first = now.date().replace(day=1)
    index = first.year * 12 + first.month - 1 - months_back
    year, month_index = divmod(index, 12)
    month = month_index + 1
    last_day = calendar.monthrange(year, month)[1]
    if day > last_day:
        return None
    if months_back == 0 and day > now.day:
        return None
    value = datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
    if value > now - timedelta(minutes=30):
        return None
    return value


def build_events():
    """Return a chronological list of ledger movements."""
    events = []
    created_at = now - timedelta(days=100)
    welcome_at = now - timedelta(days=96)

    for user in DEMO_USERS:
        events.append(
            {
                "when": welcome_at,
                "kind": "credit",
                "account": user["key"],
                "amount": Decimal("1000.00"),
                "tx_kind": "bonus",
                "description": "Welcome bonus",
                "category": "Other",
                "note": "A little something to get started.",
            }
        )

    events.extend(
        [
            {
                "when": now - timedelta(days=94),
                "kind": "credit",
                "account": "aarav",
                "amount": Decimal("5000.00"),
                "tx_kind": "deposit",
                "description": "Opening deposit",
                "category": "Other",
            },
            {
                "when": now - timedelta(days=93),
                "kind": "credit",
                "account": "priya",
                "amount": Decimal("4000.00"),
                "tx_kind": "deposit",
                "description": "Opening deposit",
                "category": "Other",
            },
        ]
    )

    for offset in (2, 1, 0):
        salary_at = month_date(offset, 1, 9)
        rent_at = month_date(offset, 2, 11)
        bills_at = month_date(offset, 4, 18)
        food_at = month_date(offset, 6, 20, 15)
        shopping_at = month_date(offset, 9, 17)
        travel_at = month_date(offset, 12, 8, 30)
        dinner_at = month_date(offset, 16, 21)
        topup_at = month_date(offset, 20, 12)
        withdraw_at = month_date(offset, 22, 16)
        transfer_at = month_date(offset, 24, 19, 40)
        return_at = month_date(offset, 26, 20, 5)
        broadband_at = month_date(offset, 27, 10)

        scheduled = [
            (salary_at, "credit", "aarav", "62000.00", "deposit",
             "Monthly salary", "Other", "Salary for the month.", None),
            (salary_at, "credit", "priya", "52000.00", "deposit",
             "Monthly salary", "Other", "Salary for the month.", None),
            (rent_at, "debit", "aarav", "18000.00", "withdrawal",
             "Monthly rent", "Rent", "Apartment rent.", None),
            (rent_at, "debit", "priya", "15000.00", "withdrawal",
             "Monthly rent", "Rent", "Apartment rent.", None),
            (bills_at, "debit", "aarav", "3200.00", "withdrawal",
             "Electricity bill", "Bills", "Monthly electricity.", None),
            (bills_at, "debit", "priya", "2500.00", "withdrawal",
             "Electricity bill", "Bills", "Monthly electricity.", None),
            (food_at, "debit", "aarav", "1850.00", "withdrawal",
             "Groceries", "Food", "Weekly groceries.", None),
            (food_at, "debit", "priya", "1400.00", "withdrawal",
             "Groceries", "Food", "Weekly groceries.", None),
            (shopping_at, "debit", "aarav", "4200.00", "withdrawal",
             "New running shoes", "Shopping", None, None),
            (shopping_at, "debit", "priya", "2800.00", "withdrawal",
             "Home supplies", "Shopping", None, None),
            (travel_at, "debit", "aarav", "2400.00", "withdrawal",
             "Cab and metro", "Travel", None, None),
            (travel_at, "debit", "priya", "1600.00", "withdrawal",
             "Weekend travel", "Travel", None, None),
            (dinner_at, "debit", "aarav", "2200.00", "withdrawal",
             "Dinner with friends", "Food", "Split later.", None),
            (dinner_at, "debit", "priya", "1750.00", "withdrawal",
             "Dinner with friends", "Food", None, None),
            (topup_at, "credit", "aarav", "5000.00", "deposit",
             "Savings top-up", "Other", "Moved from another wallet.", None),
            (topup_at, "credit", "priya", "4000.00", "deposit",
             "Savings top-up", "Other", None, None),
            (withdraw_at, "debit", "aarav", "3000.00", "withdrawal",
             "Cash withdrawal", "Other", None, None),
            (withdraw_at, "debit", "priya", "2500.00", "withdrawal",
             "Cash withdrawal", "Other", None, None),
            (broadband_at, "debit", "aarav", "999.00", "withdrawal",
             "Broadband bill", "Bills", None, None),
            (broadband_at, "debit", "priya", "999.00", "withdrawal",
             "Broadband bill", "Bills", None, None),
        ]
        for entry in scheduled:
            (when, kind, account, amount, tx_kind, description,
             category, note, _) = entry
            if when is None:
                continue
            events.append(
                {
                    "when": when,
                    "kind": kind,
                    "account": account,
                    "amount": Decimal(amount),
                    "tx_kind": tx_kind,
                    "description": description,
                    "category": category,
                    "note": note,
                }
            )

        if transfer_at:
            events.append(
                {
                    "when": transfer_at,
                    "kind": "transfer",
                    "from": "priya",
                    "to": "aarav",
                    "amount": Decimal("3500.00"),
                    "description": "Shared dinner",
                    "category": "Food",
                    "note": "Thanks for covering last week.",
                }
            )
        if return_at:
            events.append(
                {
                    "when": return_at,
                    "kind": "transfer",
                    "from": "aarav",
                    "to": "priya",
                    "amount": Decimal("1800.00"),
                    "description": "Cab share",
                    "category": "Travel",
                    "note": "Airport ride split.",
                }
            )

    events.extend(
        [
            {
                "when": month_date(0, 8, 8, 40),
                "kind": "debit",
                "account": "aarav",
                "amount": Decimal("450.00"),
                "tx_kind": "withdrawal",
                "description": "Coffee and breakfast",
                "category": "Food",
                "note": None,
            },
            {
                "when": month_date(0, 10, 13, 15),
                "kind": "debit",
                "account": "priya",
                "amount": Decimal("620.00"),
                "tx_kind": "withdrawal",
                "description": "Lunch with the team",
                "category": "Food",
                "note": None,
            },
        ]
    )

    events = [
        event
        for event in events
        if event.get("when") is not None and event["when"] <= now
    ]
    events.sort(key=lambda event: event["when"])
    return events, created_at, welcome_at


def seed(reset=False):
    """Create the demo users and their sample ledger."""
    app = create_app()
    with app.app_context():
        conn = get_db()
        existing = conn.execute(
            "SELECT id FROM users WHERE email IN (?, ?) COLLATE NOCASE",
            (DEMO_USERS[0]["email"], DEMO_USERS[1]["email"]),
        ).fetchall()

        if existing and not reset:
            print("Demo users already exist.")
            print("Run with --reset to rebuild just the demo data.")
            print(f"Login: {DEMO_USERS[0]['email']} / {DEMO_PASSWORD}")
            return

        if existing and reset:
            with transaction() as tx:
                tx.execute(
                    "DELETE FROM users WHERE email IN (?, ?) COLLATE NOCASE",
                    (DEMO_USERS[0]["email"], DEMO_USERS[1]["email"]),
                )

        password_hash = generate_password_hash(DEMO_PASSWORD)
        events, created_at, welcome_at = build_events()
        accounts = {}
        balances = {}
        latest_incoming = {}

        with transaction() as tx:
            for user in DEMO_USERS:
                cursor = tx.execute(
                    """
                    INSERT INTO users
                        (full_name, email, phone, password_hash, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        user["full_name"],
                        user["email"],
                        user["phone"],
                        password_hash,
                        created_at.isoformat(timespec="seconds"),
                    ),
                )
                user_id = cursor.lastrowid
                number = models.generate_account_number(tx)
                account_cursor = tx.execute(
                    """
                    INSERT INTO accounts
                        (user_id, account_number, balance_minor, currency,
                         created_at)
                    VALUES (?, ?, 0, ?, ?)
                    """,
                    (
                        user_id,
                        number,
                        app.config["CURRENCY_CODE"],
                        created_at.isoformat(timespec="seconds"),
                    ),
                )
                accounts[user["key"]] = {
                    "id": account_cursor.lastrowid,
                    "user_id": user_id,
                    "number": number,
                    "name": user["full_name"],
                    "email": user["email"],
                }
                balances[user["key"]] = 0

            def post(
                account_key,
                when,
                tx_kind,
                tx_type,
                amount_minor,
                description,
                category,
                note=None,
                counterparty_name=None,
                counterparty_account=None,
            ):
                balances[account_key] += (
                    amount_minor if tx_type == "credit" else -amount_minor
                )
                if balances[account_key] < 0:
                    raise RuntimeError(
                        f"Seed would overdraw {account_key}: {description}"
                    )
                account = accounts[account_key]
                tx.execute(
                    "UPDATE accounts SET balance_minor = ? WHERE id = ?",
                    (balances[account_key], account["id"]),
                )
                return models.insert_transaction(
                    tx,
                    account["id"],
                    kind=tx_kind,
                    tx_type=tx_type,
                    amount_minor=amount_minor,
                    balance_after_minor=balances[account_key],
                    description=description,
                    note=note,
                    category=category,
                    counterparty_name=counterparty_name,
                    counterparty_account=counterparty_account,
                    created_at=when.isoformat(timespec="seconds"),
                )

            for event in events:
                amount_minor = decimal_to_minor(event["amount"])
                when = event["when"]
                if event["kind"] == "transfer":
                    sender = accounts[event["from"]]
                    recipient = accounts[event["to"]]
                    category = event["category"]
                    post(
                        event["from"], when, "transfer_out", "debit",
                        amount_minor,
                        f"Transfer to {recipient['name']}",
                        category, event.get("note"),
                        recipient["name"], recipient["number"],
                    )
                    post(
                        event["to"], when, "transfer_in", "credit",
                        amount_minor,
                        f"Transfer from {sender['name']}",
                        "Other", event.get("note"),
                        sender["name"], sender["number"],
                    )
                    latest_incoming[event["to"]] = (
                        event["from"], amount_minor, when
                    )
                else:
                    post(
                        event["account"], when, event["tx_kind"],
                        event["kind"], amount_minor,
                        event["description"], event["category"],
                        event.get("note"),
                    )

            tx.execute(
                "UPDATE accounts SET balance_minor = ? WHERE id = ?",
                (balances["aarav"], accounts["aarav"]["id"]),
            )
            tx.execute(
                "UPDATE accounts SET balance_minor = ? WHERE id = ?",
                (balances["priya"], accounts["priya"]["id"]),
            )

            for key, account in accounts.items():
                models.create_notification(
                    tx,
                    account["user_id"],
                    kind="welcome",
                    title="Welcome to Mintbook",
                    body=(
                        "Your savings account is open and your welcome bonus "
                        "has landed."
                    ),
                    created_at=welcome_at.isoformat(timespec="seconds"),
                )
            for key, (sender_key, amount_minor, when) in latest_incoming.items():
                models.create_notification(
                    tx,
                    accounts[key]["user_id"],
                    kind="money_received",
                    title="Money received",
                    body=(
                        f"{accounts[sender_key]['name']} sent you "
                        f"\u20b9{amount_minor / 100:,.2f}."
                    ),
                    created_at=when.isoformat(timespec="seconds"),
                )
            tx.execute("UPDATE notifications SET is_read = 1 WHERE kind = 'welcome'")

            for key, account in accounts.items():
                other_key = "priya" if key == "aarav" else "aarav"
                nickname = accounts[other_key]["name"].split()[0]
                tx.execute(
                    """
                    INSERT INTO beneficiaries
                        (user_id, nickname, account_number, recipient_name,
                         created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        account["user_id"],
                        nickname,
                        accounts[other_key]["number"],
                        accounts[other_key]["name"],
                        (now - timedelta(days=40)).isoformat(timespec="seconds"),
                        (now - timedelta(days=40)).isoformat(timespec="seconds"),
                    ),
                )

            activity = [
                (0, "aarav", "103.21.58.14", "Mintbook demo seed"),
                (1, "aarav", "103.21.58.14", "Windows 11 - Chrome"),
                (3, "aarav", "49.36.81.202", "Android - Chrome"),
                (6, "aarav", "49.36.81.202", "Windows 11 - Edge"),
                (1, "priya", "157.48.12.90", "macOS - Safari"),
                (4, "priya", "157.48.12.90", "iPhone - Safari"),
            ]
            for days_ago, key, ip, agent in activity:
                tx.execute(
                    """
                    INSERT INTO login_events
                        (user_id, ip_address, user_agent, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        accounts[key]["user_id"],
                        ip,
                        agent,
                        (now - timedelta(days=days_ago)).isoformat(
                            timespec="seconds"
                        ),
                    ),
                )

        print("Demo data ready.")
        for key, account in accounts.items():
            print(
                f"  {account['name']}: {account['email']} / {DEMO_PASSWORD}"
                f" | account {account['number']}"
                f" | balance \u20b9{balances[key] / 100:,.2f}"
            )
        print("Open http://127.0.0.1:5000 and log in.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed Mintbook demo data.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Rebuild the demo users (leaves other accounts untouched).",
    )
    args = parser.parse_args()
    seed(reset=args.reset)
