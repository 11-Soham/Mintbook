"""Database access and the core banking operations.

All money is stored as integer minor units (paise/cents). Every operation
that moves money runs inside a single SQLite transaction.
"""

import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import current_app

from .db import get_db, transaction
from .utils import decimal_to_minor, format_money

REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class DuplicateEmail(Exception):
    """Raised when a signup uses an email that already exists."""


class InsufficientFunds(Exception):
    """Raised when a debit would take the balance below zero."""


class DailyLimitExceeded(Exception):
    """Raised when a transfer would exceed the daily transfer limit."""


class DuplicateBeneficiary(Exception):
    """Raised when the same beneficiary account is saved twice."""


def utc_now():
    """Return the current UTC time."""
    return datetime.now(timezone.utc)


def iso_now():
    """Return the current UTC timestamp in stored ISO format."""
    return utc_now().isoformat(timespec="seconds")


def generate_account_number(conn):
    """Generate an unused 12-digit account number."""
    random = secrets.SystemRandom()
    for _ in range(40):
        number = str(random.randint(1, 9)) + "".join(
            str(random.randint(0, 9)) for _ in range(11)
        )
        exists = conn.execute(
            "SELECT 1 FROM accounts WHERE account_number = ?", (number,)
        ).fetchone()
        if not exists:
            return number
    raise RuntimeError("Unable to allocate a unique account number.")


def generate_reference(created_at=None):
    """Create a transaction reference in the MB-YYYYMMDD-XXXXXX format."""
    timestamp = created_at or utc_now()
    if isinstance(timestamp, str):
        try:
            timestamp = datetime.fromisoformat(timestamp)
        except ValueError:
            timestamp = utc_now()
    suffix = "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(6))
    return f"MB-{timestamp:%Y%m%d}-{suffix}"


# ---------------------------------------------------------------------------
# Users and accounts
# ---------------------------------------------------------------------------


def get_user(user_id):
    """Fetch a user by primary key."""
    return get_db().execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()


def get_user_by_email(email):
    """Fetch a user by email, case-insensitively."""
    return get_db().execute(
        "SELECT * FROM users WHERE email = ?", (str(email or "").strip(),)
    ).fetchone()


def get_account_for_user(user_id):
    """Fetch the account belonging to a user."""
    return get_db().execute(
        "SELECT * FROM accounts WHERE user_id = ?", (user_id,)
    ).fetchone()


def get_account_by_id(account_id):
    """Fetch an account by primary key."""
    return get_db().execute(
        "SELECT * FROM accounts WHERE id = ?", (account_id,)
    ).fetchone()


def get_account_by_number(number):
    """Fetch an account by its 12-digit number."""
    return get_db().execute(
        "SELECT * FROM accounts WHERE account_number = ?", (number,)
    ).fetchone()


def register_user(full_name, email, phone, password_hash):
    """Create a user, savings account and welcome bonus atomically."""
    welcome_minor = decimal_to_minor(current_app.config["WELCOME_BONUS"])
    created_at = iso_now()

    with transaction() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO users
                    (full_name, email, phone, password_hash, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (full_name, email, phone or None, password_hash, created_at),
            )
        except sqlite3.IntegrityError as exc:
            raise DuplicateEmail from exc

        user_id = cursor.lastrowid
        account_number = generate_account_number(conn)
        account_cursor = conn.execute(
            """
            INSERT INTO accounts
                (user_id, account_number, balance_minor, currency, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                user_id,
                account_number,
                welcome_minor,
                current_app.config["CURRENCY_CODE"],
                created_at,
            ),
        )
        account_id = account_cursor.lastrowid

        insert_transaction(
            conn,
            account_id,
            kind="bonus",
            tx_type="credit",
            amount_minor=welcome_minor,
            balance_after_minor=welcome_minor,
            description="Welcome bonus",
            note="A little something to get you started.",
            category="Other",
            created_at=created_at,
        )
        create_notification(
            conn,
            user_id,
            kind="welcome",
            title="Welcome to Mintbook",
            body=(
                f"We added {format_money(welcome_minor)} to your new savings "
                "account as a welcome bonus."
            ),
            created_at=created_at,
        )

        return user_id, account_id


def create_login_event(user_id, ip_address, user_agent):
    """Record a successful login."""
    get_db().execute(
        """
        INSERT INTO login_events (user_id, ip_address, user_agent, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (user_id, ip_address, (user_agent or "")[:220], iso_now()),
    )


def list_login_events(user_id, limit=10):
    """Return recent login activity for a user."""
    return get_db().execute(
        """
        SELECT * FROM login_events
        WHERE user_id = ?
        ORDER BY created_at DESC, id DESC
        LIMIT ?
        """,
        (user_id, limit),
    ).fetchall()


def register_failed_attempt(user):
    """Increment failed attempts, locking the account after five tries."""
    attempts = int(user["failed_attempts"] or 0) + 1
    locked_until = None
    if attempts >= 5:
        locked_until = (utc_now() + timedelta(minutes=15)).isoformat(
            timespec="seconds"
        )
        attempts = 0
    get_db().execute(
        "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
        (attempts, locked_until, user["id"]),
    )
    return attempts, locked_until


def reset_failed_attempts(user_id):
    """Clear failed login counters after a successful login."""
    get_db().execute(
        "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE id = ?",
        (user_id,),
    )


def update_profile(user_id, full_name, phone):
    """Update editable profile fields."""
    get_db().execute(
        "UPDATE users SET full_name = ?, phone = ? WHERE id = ?",
        (full_name, phone or None, user_id),
    )


def update_password(user_id, password_hash):
    """Store a new password hash and notify the account owner."""
    created_at = iso_now()
    with transaction() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (password_hash, user_id),
        )
        create_notification(
            conn,
            user_id,
            kind="security",
            title="Password changed",
            body=(
                "Your Mintbook password was changed. If this wasn't you, "
                "contact support immediately."
            ),
            created_at=created_at,
        )


def close_account(user_id):
    """Mark an account as closed."""
    get_db().execute(
        "UPDATE users SET is_closed = 1 WHERE id = ?", (user_id,)
    )


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


def insert_transaction(
    conn,
    account_id,
    *,
    kind,
    tx_type,
    amount_minor,
    balance_after_minor,
    description,
    note=None,
    category=None,
    status="completed",
    counterparty_name=None,
    counterparty_account=None,
    created_at=None,
    reference=None,
):
    """Insert one ledger row and return the saved transaction."""
    timestamp = created_at or iso_now()
    attempt = 0
    while True:
        ref = reference or generate_reference(timestamp)
        try:
            cursor = conn.execute(
                """
                INSERT INTO transactions (
                    account_id, reference, kind, type, amount_minor,
                    balance_after_minor, description, note, category, status,
                    counterparty_name, counterparty_account, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    account_id,
                    ref,
                    kind,
                    tx_type,
                    amount_minor,
                    balance_after_minor,
                    description,
                    note,
                    category,
                    status,
                    counterparty_name,
                    counterparty_account,
                    timestamp,
                ),
            )
        except sqlite3.IntegrityError:
            attempt += 1
            if reference or attempt >= 6:
                raise
            continue
        return conn.execute(
            "SELECT * FROM transactions WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()


def get_transaction_by_reference(account_id, reference):
    """Fetch one transaction that belongs to an account."""
    return get_db().execute(
        """
        SELECT * FROM transactions
        WHERE account_id = ? AND reference = ?
        """,
        (account_id, reference),
    ).fetchone()


def recent_transactions(account_id, limit=5):
    """Return the newest transactions for an account."""
    return get_db().execute(
        """
        SELECT * FROM transactions
        WHERE account_id = ?
        ORDER BY created_at DESC, id DESC
        LIMIT ?
        """,
        (account_id, limit),
    ).fetchall()


def _transaction_filters(account_id, filters):
    """Build a parameterised WHERE clause for history queries."""
    clauses = ["account_id = ?"]
    params = [account_id]

    if filters.get("type") in ("credit", "debit"):
        clauses.append("type = ?")
        params.append(filters["type"])
    if filters.get("date_from"):
        clauses.append("date(created_at) >= ?")
        params.append(filters["date_from"])
    if filters.get("date_to"):
        clauses.append("date(created_at) <= ?")
        params.append(filters["date_to"])
    if filters.get("min_minor") is not None:
        clauses.append("amount_minor >= ?")
        params.append(filters["min_minor"])
    if filters.get("max_minor") is not None:
        clauses.append("amount_minor <= ?")
        params.append(filters["max_minor"])
    if filters.get("q"):
        term = str(filters["q"]).replace("\\", "\\\\").replace("%", "\\%")
        term = term.replace("_", "\\_")
        pattern = f"%{term}%"
        clauses.append(
            """
            (note LIKE ? ESCAPE '\\' OR reference LIKE ? ESCAPE '\\'
             OR description LIKE ? ESCAPE '\\'
             OR COALESCE(counterparty_name, '') LIKE ? ESCAPE '\\')
            """
        )
        params.extend([pattern] * 4)

    return " AND ".join(clauses), params


def list_transactions(account_id, filters=None, page=1, per_page=None, limit=None):
    """Return a filtered, paginated slice of transaction history."""
    filters = filters or {}
    per_page = per_page or current_app.config["TRANSACTIONS_PER_PAGE"]
    where, params = _transaction_filters(account_id, filters)
    conn = get_db()

    if limit is not None:
        rows = conn.execute(
            f"""
            SELECT * FROM transactions
            WHERE {where}
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (*params, limit),
        ).fetchall()
        return rows, len(rows)

    total = conn.execute(
        f"SELECT COUNT(*) FROM transactions WHERE {where}", params
    ).fetchone()[0]
    offset = max(0, (page - 1) * per_page)
    rows = conn.execute(
        f"""
        SELECT * FROM transactions
        WHERE {where}
        ORDER BY created_at DESC, id DESC
        LIMIT ? OFFSET ?
        """,
        (*params, per_page, offset),
    ).fetchall()
    return rows, total


def month_totals(account_id, start_date, end_date):
    """Return credit/debit totals for an inclusive date range."""
    row = get_db().execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN type = 'credit' THEN amount_minor END), 0)
                AS credits,
            COALESCE(SUM(CASE WHEN type = 'debit' THEN amount_minor END), 0)
                AS debits,
            COUNT(*) AS count
        FROM transactions
        WHERE account_id = ? AND date(created_at) BETWEEN ? AND ?
        """,
        (account_id, start_date, end_date),
    ).fetchone()
    return row


def category_totals(account_id, start_date, end_date):
    """Return money-out totals grouped by spending category."""
    return get_db().execute(
        """
        SELECT COALESCE(category, 'Other') AS category,
               SUM(amount_minor) AS total,
               COUNT(*) AS count
        FROM transactions
        WHERE account_id = ?
          AND type = 'debit'
          AND date(created_at) BETWEEN ? AND ?
        GROUP BY COALESCE(category, 'Other')
        ORDER BY total DESC
        """,
        (account_id, start_date, end_date),
    ).fetchall()


def balance_before(account_id, start_date):
    """Calculate the opening balance before a given date."""
    row = get_db().execute(
        """
        SELECT COALESCE(
            SUM(CASE WHEN type = 'credit' THEN amount_minor
                     ELSE -amount_minor END), 0
        ) AS opening
        FROM transactions
        WHERE account_id = ? AND date(created_at) < ?
        """,
        (account_id, start_date),
    ).fetchone()
    return row["opening"]


def transfer_total_today(account_id, conn=None):
    """Total outgoing transfers already completed today (UTC)."""
    conn = conn or get_db()
    row = conn.execute(
        """
        SELECT COALESCE(SUM(amount_minor), 0) AS total
        FROM transactions
        WHERE account_id = ?
          AND kind = 'transfer_out'
          AND status = 'completed'
          AND date(created_at) = date('now')
        """,
        (account_id,),
    ).fetchone()
    return row["total"]


def daily_transfer_remaining(account_id):
    """Return how much of the daily transfer allowance is left."""
    limit_minor = decimal_to_minor(current_app.config["DAILY_TRANSFER_LIMIT"])
    return max(0, limit_minor - transfer_total_today(account_id))


def _account_or_raise(conn, account_id):
    account = conn.execute(
        "SELECT * FROM accounts WHERE id = ?", (account_id,)
    ).fetchone()
    if account is None:
        raise ValueError("Account not found.")
    return account


def deposit_funds(account_id, amount_minor, note=None):
    """Add virtual money to an account and record the ledger entry."""
    with transaction() as conn:
        account = _account_or_raise(conn, account_id)
        new_balance = account["balance_minor"] + amount_minor
        conn.execute(
            "UPDATE accounts SET balance_minor = ? WHERE id = ?",
            (new_balance, account_id),
        )
        return insert_transaction(
            conn,
            account_id,
            kind="deposit",
            tx_type="credit",
            amount_minor=amount_minor,
            balance_after_minor=new_balance,
            description="Deposit",
            note=note or None,
            category="Other",
        )


def withdraw_funds(account_id, amount_minor, note=None, category="Other"):
    """Debit an account after checking the available balance."""
    with transaction() as conn:
        cursor = conn.execute(
            """
            UPDATE accounts SET balance_minor = balance_minor - ?
            WHERE id = ? AND balance_minor >= ?
            """,
            (amount_minor, account_id, amount_minor),
        )
        if cursor.rowcount == 0:
            raise InsufficientFunds
        account = _account_or_raise(conn, account_id)
        return insert_transaction(
            conn,
            account_id,
            kind="withdrawal",
            tx_type="debit",
            amount_minor=amount_minor,
            balance_after_minor=account["balance_minor"],
            description="Withdrawal",
            note=note or None,
            category=category,
        )


def transfer_funds(
    sender_account_id,
    recipient_account_id,
    amount_minor,
    *,
    sender_name,
    recipient_name,
    note=None,
    category="Other",
):
    """Move money between two accounts as one atomic database transaction."""
    if sender_account_id == recipient_account_id:
        raise ValueError("You can't transfer money to your own account.")

    limit_minor = decimal_to_minor(current_app.config["DAILY_TRANSFER_LIMIT"])
    with transaction() as conn:
        sender = _account_or_raise(conn, sender_account_id)
        recipient = _account_or_raise(conn, recipient_account_id)

        already_sent = transfer_total_today(sender_account_id, conn=conn)
        if already_sent + amount_minor > limit_minor:
            raise DailyLimitExceeded(max(0, limit_minor - already_sent))

        cursor = conn.execute(
            """
            UPDATE accounts SET balance_minor = balance_minor - ?
            WHERE id = ? AND balance_minor >= ?
            """,
            (amount_minor, sender_account_id, amount_minor),
        )
        if cursor.rowcount == 0:
            raise InsufficientFunds

        conn.execute(
            "UPDATE accounts SET balance_minor = balance_minor + ? WHERE id = ?",
            (amount_minor, recipient_account_id),
        )

        sender_balance = _account_or_raise(conn, sender_account_id)["balance_minor"]
        recipient_balance = _account_or_raise(conn, recipient_account_id)[
            "balance_minor"
        ]

        out_tx = insert_transaction(
            conn,
            sender_account_id,
            kind="transfer_out",
            tx_type="debit",
            amount_minor=amount_minor,
            balance_after_minor=sender_balance,
            description=f"Transfer to {recipient_name}",
            note=note or None,
            category=category,
            counterparty_name=recipient_name,
            counterparty_account=recipient["account_number"],
        )
        in_tx = insert_transaction(
            conn,
            recipient_account_id,
            kind="transfer_in",
            tx_type="credit",
            amount_minor=amount_minor,
            balance_after_minor=recipient_balance,
            description=f"Transfer from {sender_name}",
            note=note or None,
            category="Other",
            counterparty_name=sender_name,
            counterparty_account=sender["account_number"],
        )
        create_notification(
            conn,
            recipient["user_id"],
            kind="money_received",
            title="Money received",
            body=f"{sender_name} sent you {format_money(amount_minor)}.",
        )
        return out_tx, in_tx


# ---------------------------------------------------------------------------
# Beneficiaries
# ---------------------------------------------------------------------------


def list_beneficiaries(user_id):
    """Return all saved beneficiaries for a user."""
    return get_db().execute(
        """
        SELECT * FROM beneficiaries
        WHERE user_id = ?
        ORDER BY nickname COLLATE NOCASE
        """,
        (user_id,),
    ).fetchall()


def get_beneficiary(user_id, beneficiary_id):
    """Fetch one beneficiary owned by a user."""
    return get_db().execute(
        "SELECT * FROM beneficiaries WHERE id = ? AND user_id = ?",
        (beneficiary_id, user_id),
    ).fetchone()


def add_beneficiary(user_id, nickname, account_number, recipient_name):
    """Save a beneficiary for quick transfers."""
    now = iso_now()
    try:
        get_db().execute(
            """
            INSERT INTO beneficiaries
                (user_id, nickname, account_number, recipient_name,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, nickname, account_number, recipient_name, now, now),
        )
    except sqlite3.IntegrityError as exc:
        raise DuplicateBeneficiary from exc


def update_beneficiary(beneficiary_id, user_id, nickname, account_number,
                       recipient_name):
    """Update a saved beneficiary."""
    try:
        get_db().execute(
            """
            UPDATE beneficiaries
            SET nickname = ?, account_number = ?, recipient_name = ?,
                updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (nickname, account_number, recipient_name, iso_now(),
             beneficiary_id, user_id),
        )
    except sqlite3.IntegrityError as exc:
        raise DuplicateBeneficiary from exc


def delete_beneficiary(beneficiary_id, user_id):
    """Remove a saved beneficiary."""
    get_db().execute(
        "DELETE FROM beneficiaries WHERE id = ? AND user_id = ?",
        (beneficiary_id, user_id),
    )


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


def create_notification(conn, user_id, *, kind, title, body, created_at=None):
    """Insert an in-app notification."""
    conn.execute(
        """
        INSERT INTO notifications (user_id, kind, title, body, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, kind, title, body, created_at or iso_now()),
    )


def list_notifications(user_id, limit=50):
    """Return the newest notifications for a user."""
    return get_db().execute(
        """
        SELECT * FROM notifications
        WHERE user_id = ?
        ORDER BY created_at DESC, id DESC
        LIMIT ?
        """,
        (user_id, limit),
    ).fetchall()


def unread_notification_count(user_id):
    """Count unread notifications for the bell badge."""
    row = get_db().execute(
        "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
        (user_id,),
    ).fetchone()
    return row[0] if row else 0


def mark_all_notifications_read(user_id):
    """Mark every notification as read for a user."""
    get_db().execute(
        "UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0",
        (user_id,),
    )
