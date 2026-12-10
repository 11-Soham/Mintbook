"""Signup, login and logout routes."""

from datetime import datetime, timezone
from math import ceil

from flask import (
    Blueprint,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from .. import models
from ..utils import (
    clean_text,
    client_ip,
    validate_email,
    validate_password_strength,
    validate_phone,
)

bp = Blueprint("auth", __name__)


def _lock_minutes_remaining(user):
    """Return whole minutes left on a lock, or 0 when unlocked."""
    locked_until = user["locked_until"]
    if not locked_until:
        return 0
    try:
        until = datetime.fromisoformat(locked_until)
    except ValueError:
        return 0
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    remaining = (until - models.utc_now()).total_seconds()
    return max(0, ceil(remaining / 60))


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    """Create a new Mintbook account."""
    if g.get("user"):
        return redirect(url_for("dashboard.index"))

    form = {"full_name": "", "email": "", "phone": ""}
    errors = {}

    if request.method == "POST":
        form["full_name"] = clean_text(request.form.get("full_name"), 80)
        form["email"] = clean_text(request.form.get("email"), 254)
        form["phone"] = clean_text(request.form.get("phone"), 20)
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if len(form["full_name"]) < 2:
            errors["full_name"] = "Please enter your full name."
        elif len(form["full_name"]) > 80:
            errors["full_name"] = "Please keep your name under 80 characters."

        email = validate_email(form["email"])
        if not email:
            errors["email"] = "Enter a valid email address, like you@example.com."

        phone = validate_phone(form["phone"])
        if phone is None:
            errors["phone"] = "Enter a valid phone number, or leave it blank."

        password_error = validate_password_strength(password)
        if password_error:
            errors["password"] = password_error
        if password != confirm:
            errors["confirm_password"] = "The two passwords don't match."

        if not errors:
            try:
                user_id, _account_id = models.register_user(
                    form["full_name"],
                    email,
                    phone,
                    generate_password_hash(password),
                )
            except models.DuplicateEmail:
                errors["email"] = (
                    "This email is already registered. Try logging in instead."
                )
            else:
                session.clear()
                session["user_id"] = user_id
                session.permanent = True
                models.create_login_event(
                    user_id,
                    client_ip(),
                    request.headers.get("User-Agent", ""),
                )
                first_name = form["full_name"].split()[0]
                flash(
                    f"Welcome to Mintbook, {first_name}. Your account is ready.",
                    "success",
                )
                return redirect(url_for("dashboard.index"))

    return render_template(
        "auth/signup.html",
        title="Create your account",
        form=form,
        errors=errors,
    )


@bp.route("/login", methods=["GET", "POST"])
def login():
    """Sign a user in with email and password."""
    if g.get("user"):
        return redirect(url_for("dashboard.index"))

    form = {"email": ""}
    errors = {}

    if request.method == "POST":
        form["email"] = clean_text(request.form.get("email"), 254)
        password = request.form.get("password", "")

        if not form["email"]:
            errors["email"] = "Enter the email linked to your account."
        if not password:
            errors["password"] = "Enter your password."

        if not errors:
            user = models.get_user_by_email(form["email"])
            if user is not None and user["is_closed"]:
                errors["form"] = (
                    "This account has been closed. Contact support if you "
                    "think this is a mistake."
                )
            elif user is not None:
                minutes = _lock_minutes_remaining(user)
                if minutes:
                    errors["form"] = (
                        "Too many failed attempts. Please try again in "
                        f"{minutes} minute{'s' if minutes != 1 else ''}."
                    )
                else:
                    if user["locked_until"]:
                        models.reset_failed_attempts(user["id"])
                    if check_password_hash(user["password_hash"], password):
                        models.reset_failed_attempts(user["id"])
                        session.clear()
                        session["user_id"] = user["id"]
                        session.permanent = True
                        models.create_login_event(
                            user["id"],
                            client_ip(),
                            request.headers.get("User-Agent", ""),
                        )
                        first_name = user["full_name"].split()[0]
                        flash(f"Welcome back, {first_name}.", "success")
                        return redirect(url_for("dashboard.index"))

                    attempts, locked_until = models.register_failed_attempt(user)
                    if locked_until:
                        errors["form"] = (
                            "Too many failed attempts. Login is locked for "
                            "15 minutes."
                        )
                    else:
                        left = 5 - attempts
                        errors["form"] = (
                            "Email or password is incorrect. "
                            f"{left} attempt{'s' if left != 1 else ''} left."
                        )
            else:
                errors["form"] = "Email or password is incorrect."

    return render_template(
        "auth/login.html",
        title="Log in",
        form=form,
        errors=errors,
    )


@bp.post("/logout")
def logout():
    """End the current session."""
    session.clear()
    flash("You've been logged out. See you soon.", "info")
    return redirect(url_for("auth.landing"))


@bp.get("/")
def landing():
    """Public marketing page."""
    if g.get("user"):
        return redirect(url_for("dashboard.index"))
    return render_template("landing.html", title="Virtual banking, made simple")
