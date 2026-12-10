"""Mintbook application factory."""

import hmac
from datetime import datetime
from pathlib import Path

from flask import Flask, flash, g, redirect, render_template, request, session, url_for

from . import db, models
from .config import BASE_DIR, Config
from .utils import (
    decimal_to_minor,
    format_date,
    format_datetime,
    format_money,
    format_month,
    generate_csrf_token,
    initials,
    mask_account,
    spaced_account,
    url_with_page,
)


def _resolve_database_path(value):
    """Turn a DATABASE_URL setting into a filesystem path."""
    raw = str(value or "").strip()
    if raw.startswith("sqlite:///"):
        raw = raw[len("sqlite:///"):]
    if raw == ":memory:":
        return raw
    path = Path(raw)
    if not path.is_absolute():
        path = BASE_DIR / path
    return str(path)


def create_app(test_config=None):
    """Create and configure the Flask application."""
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)

    if test_config:
        if isinstance(test_config, dict):
            app.config.from_mapping(test_config)
        else:
            app.config.from_object(test_config)

    app.config.setdefault(
        "DATABASE_PATH",
        _resolve_database_path(app.config.get("DATABASE_URL")),
    )
    if not app.config.get("DATABASE_PATH"):
        app.config["DATABASE_PATH"] = str(
            Path(app.instance_path) / "mintbook.sqlite"
        )
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["DATABASE_PATH"]).parent.mkdir(
        parents=True, exist_ok=True
    )

    app.config["SESSION_COOKIE_NAME"] = "mintbook_session"

    db.init_app(app)

    from .routes import (
        auth,
        beneficiaries,
        dashboard,
        profile,
        transactions,
        transfers,
    )

    app.register_blueprint(auth.bp)
    app.register_blueprint(dashboard.bp)
    app.register_blueprint(transfers.bp)
    app.register_blueprint(transactions.bp)
    app.register_blueprint(beneficiaries.bp)
    app.register_blueprint(profile.bp)

    @app.before_request
    def load_logged_in_user():
        if request.endpoint == "static":
            return None
        user_id = session.get("user_id")
        g.user = models.get_user(user_id) if user_id else None
        if g.user is not None and g.user["is_closed"]:
            session.clear()
            g.user = None
        g.account = (
            models.get_account_for_user(g.user["id"]) if g.user else None
        )
        return None

    @app.before_request
    def protect_post_requests():
        if request.method != "POST":
            return None
        expected = session.get("_csrf_token")
        supplied = request.form.get("_csrf_token") or request.headers.get(
            "X-CSRF-Token"
        )
        if not expected or not supplied or not hmac.compare_digest(
            expected, supplied
        ):
            flash("Your session expired. Please try that again.", "error")
            if g.get("user"):
                return redirect(url_for("dashboard.index"))
            return redirect(url_for("auth.login"))
        return None

    @app.context_processor
    def inject_shared_context():
        user = g.get("user")
        return {
            "current_user": user,
            "current_account": g.get("account"),
            "unread_count": (
                models.unread_notification_count(user["id"]) if user else 0
            ),
            "csrf_token": generate_csrf_token,
            "categories": ["Food", "Bills", "Shopping", "Travel", "Rent",
                           "Other"],
            "currency_symbol": app.config["CURRENCY_SYMBOL"],
            "current_year": models.utc_now().year,
            "today_label": datetime.now().strftime("%A, %d %B"),
            "greeting": (
                "Good morning"
                if datetime.now().hour < 12
                else "Good afternoon"
                if datetime.now().hour < 17
                else "Good evening"
            ),
            "daily_limit": app.config["DAILY_TRANSFER_LIMIT"],
            "daily_limit_minor": decimal_to_minor(
                app.config["DAILY_TRANSFER_LIMIT"]
            ),
            "password_threshold": app.config[
                "TRANSFER_PASSWORD_THRESHOLD"
            ],
            "password_threshold_minor": decimal_to_minor(
                app.config["TRANSFER_PASSWORD_THRESHOLD"]
            ),
            "url_with_page": url_with_page,
        }

    app.jinja_env.filters["money"] = format_money
    app.jinja_env.filters["dt"] = format_datetime
    app.jinja_env.filters["date_only"] = format_date
    app.jinja_env.filters["month_label"] = format_month
    app.jinja_env.filters["initials"] = initials
    app.jinja_env.filters["mask_account"] = mask_account
    app.jinja_env.filters["spaced_account"] = spaced_account

    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        return response

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(error):
        app.logger.exception("Unhandled error: %s", error)
        conn = g.get("db")
        if conn is not None and conn.in_transaction:
            conn.rollback()
        return render_template("errors/500.html"), 500

    return app
