"""Shared helpers: validation, formatting, CSRF and auth guards."""

import calendar
import re
import secrets
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import (
    current_app,
    flash,
    g,
    redirect,
    request,
    session,
    url_for,
)

CATEGORIES = ["Food", "Bills", "Shopping", "Travel", "Rent", "Other"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^[0-9+\-()\s]{7,20}$")
AMOUNT_RE = re.compile(r"^\d{1,9}(\.\d{1,2})?$")
ACCOUNT_RE = re.compile(r"^\d{12}$")
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

_CURRENCY_CHARS = "\u20b9$\u20ac\u00a3\u00a5"


def clean_text(value, max_length=120):
    """Trim a user-supplied string and cap its length."""
    if value is None:
        return ""
    return str(value).strip()[:max_length]


def validate_email(value):
    """Return a normalised email address or None when invalid."""
    email = clean_text(value, 254).lower()
    if not email or not EMAIL_RE.match(email):
        return None
    return email


def validate_phone(value):
    """Validate an optional phone number. Empty is allowed."""
    phone = clean_text(value, 20)
    if not phone:
        return ""
    if not PHONE_RE.match(phone):
        return None
    digits = re.sub(r"\D", "", phone)
    if not 7 <= len(digits) <= 15:
        return None
    return phone


def validate_password_strength(password):
    """Return an error message when the password is too weak."""
    if not password or len(password) < 8:
        return "Use at least 8 characters for your password."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Include at least one letter and one number in your password."
    return None


def parse_amount(raw, *, maximum=None, minimum_minor=1):
    """Parse a money string into integer minor units.

    Returns a ``(minor, error)`` pair. Only whole paise/cents are accepted so
    no rounding can silently take place.
    """
    if maximum is None:
        maximum = current_app.config["MAX_TRANSACTION_AMOUNT"]

    text = clean_text(raw, 24).replace(",", "").replace(" ", "")
    for char in _CURRENCY_CHARS:
        text = text.replace(char, "")

    if not text:
        return None, "Enter an amount to continue."
    if not AMOUNT_RE.match(text):
        return None, "Enter a valid amount with up to 2 decimal places."

    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None, "Enter a valid amount with up to 2 decimal places."

    if not amount.is_finite() or amount <= 0:
        return None, "Enter an amount greater than zero."
    if amount > maximum:
        limit = format_money(decimal_to_minor(maximum))
        return None, f"That amount is above the limit of {limit}."

    minor = decimal_to_minor(amount)
    if minor < minimum_minor:
        return None, "Enter an amount greater than zero."
    return minor, None


def decimal_to_minor(value):
    """Convert a Decimal amount to integer minor units."""
    amount = Decimal(value).quantize(Decimal("0.01"))
    return int(amount * 100)


def minor_to_decimal(minor):
    """Convert integer minor units to an exact Decimal amount."""
    return (Decimal(int(minor)) / Decimal(100)).quantize(Decimal("0.01"))


def _group_digits(whole, indian=False):
    """Group a whole-number string with Indian or western separators."""
    if indian and len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        return ",".join(groups) + "," + tail
    return f"{int(whole):,}" if whole else "0"


def format_money(minor, symbol=None):
    """Format integer minor units as a display amount."""
    if minor is None:
        minor = 0
    symbol = current_app.config["CURRENCY_SYMBOL"] if symbol is None else symbol
    minor = int(minor)
    sign = "\u2212" if minor < 0 else ""
    whole, paise = divmod(abs(minor), 100)
    indian = symbol == "\u20b9"
    return f"{sign}{symbol}{_group_digits(str(whole), indian)}.{paise:02d}"


def format_amount_plain(minor):
    """Return a plain decimal string suitable for CSV exports."""
    return f"{minor_to_decimal(minor):.2f}"


def mask_account(number):
    """Mask all but the last four digits of an account number."""
    number = str(number or "")
    return f"\u2022\u2022\u2022\u2022 \u2022\u2022\u2022\u2022 {number[-4:]}"


def spaced_account(number):
    """Format a 12-digit account number in groups of four."""
    number = str(number or "")
    return " ".join(number[i:i + 4] for i in range(0, len(number), 4))


def normalize_account_number(value):
    """Strip separators from an account number and validate its shape."""
    number = re.sub(r"[\s\-]", "", clean_text(value, 24))
    if not ACCOUNT_RE.match(number):
        return None
    return number


def format_datetime(value, include_time=True):
    """Format a stored ISO timestamp for the interface."""
    if not value:
        return ""
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone()
    except (TypeError, ValueError):
        return str(value)
    if not include_time:
        return f"{parsed.day} {parsed.strftime('%b %Y')}"
    clock = parsed.strftime("%I:%M %p").lstrip("0")
    return f"{parsed.day} {parsed.strftime('%b %Y')}, {clock}"


def format_date(value):
    """Format a stored ISO timestamp as a date only."""
    return format_datetime(value, include_time=False)


def format_month(month):
    """Turn a YYYY-MM value into a readable label."""
    try:
        parsed = datetime.strptime(month, "%Y-%m")
    except (TypeError, ValueError):
        return month
    return parsed.strftime("%B %Y")


def current_month():
    """Return the current UTC month as YYYY-MM."""
    return date.today().strftime("%Y-%m")


def month_bounds(month=None):
    """Return inclusive start/end date strings for a YYYY-MM month."""
    if not month or not MONTH_RE.match(str(month)):
        month = current_month()
    year, month_number = (int(part) for part in month.split("-"))
    last_day = calendar.monthrange(year, month_number)[1]
    start = date(year, month_number, 1).isoformat()
    end = date(year, month_number, last_day).isoformat()
    return start, end


def initials(name):
    """Build short initials from a person's full name."""
    parts = [part for part in str(name or "").split() if part]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def generate_csrf_token():
    """Return the session CSRF token, creating one if needed."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def client_ip():
    """Return the browser's remote address for login activity."""
    return request.remote_addr or "Unknown"


def login_required(view):
    """Protect a view behind an authenticated, active session."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("user") is None:
            flash("Please log in to continue.", "info")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def url_with_page(page):
    """Build the current URL with a replaced page parameter."""
    args = request.args.to_dict()
    args["page"] = page
    return url_for(request.endpoint, **args)
