"""Application configuration loaded from environment variables."""

import os
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _decimal_env(name: str, fallback: str) -> Decimal:
    """Read a decimal setting from the environment, falling back safely."""
    try:
        return Decimal(os.environ.get(name, fallback))
    except InvalidOperation:
        return Decimal(fallback)


class Config:
    """Default settings for local development."""

    SECRET_KEY = os.environ.get(
        "SECRET_KEY", "mintbook-local-development-key-change-me"
    )

    DATABASE_URL = os.environ.get("DATABASE_URL", "instance/mintbook.sqlite")

    CURRENCY_SYMBOL = os.environ.get("CURRENCY_SYMBOL", "\u20b9")
    CURRENCY_CODE = os.environ.get("CURRENCY_CODE", "INR")

    DAILY_TRANSFER_LIMIT = _decimal_env("DAILY_TRANSFER_LIMIT", "50000")
    TRANSFER_PASSWORD_THRESHOLD = _decimal_env(
        "TRANSFER_PASSWORD_THRESHOLD", "10000"
    )
    MAX_TRANSACTION_AMOUNT = Decimal("1000000")
    MAX_BALANCE = Decimal("999999999.99")
    WELCOME_BONUS = Decimal("1000.00")

    TRANSACTIONS_PER_PAGE = 10
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024
