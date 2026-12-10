"""Profile, password management, security activity and account closure."""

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
    login_required,
    validate_password_strength,
    validate_phone,
)

bp = Blueprint("profile", __name__)


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def index():
    """Edit name and phone details."""
    form = {
        "full_name": g.user["full_name"],
        "phone": g.user["phone"] or "",
    }
    errors = {}

    if request.method == "POST":
        form["full_name"] = clean_text(request.form.get("full_name"), 80)
        form["phone"] = clean_text(request.form.get("phone"), 20)

        if len(form["full_name"]) < 2:
            errors["full_name"] = "Please enter your full name."
        phone = validate_phone(form["phone"])
        if phone is None:
            errors["phone"] = "Enter a valid phone number, or leave it blank."

        if not errors:
            models.update_profile(g.user["id"], form["full_name"], phone)
            flash("Your profile has been updated.", "success")
            return redirect(url_for("profile.index"))

    return render_template(
        "profile/index.html",
        title="Profile",
        form=form,
        errors=errors,
    )


@bp.route("/profile/password", methods=["GET", "POST"])
@login_required
def change_password():
    """Change the account password after verifying the current one."""
    errors = {}

    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not check_password_hash(
            g.user["password_hash"], current_password
        ):
            errors["current_password"] = "Your current password is incorrect."
        password_error = validate_password_strength(new_password)
        if password_error:
            errors["new_password"] = password_error
        elif new_password == current_password:
            errors["new_password"] = "Choose a password you haven't used here."
        if new_password != confirm_password:
            errors["confirm_password"] = "The two passwords don't match."

        if not errors:
            models.update_password(
                g.user["id"], generate_password_hash(new_password)
            )
            flash(
                "Password updated. Use your new password next time you log in.",
                "success",
            )
            return redirect(url_for("profile.security"))

    return render_template(
        "profile/password.html",
        title="Change password",
        errors=errors,
    )


@bp.get("/profile/security")
@login_required
def security():
    """Show recent login activity."""
    events = models.list_login_events(g.user["id"], limit=12)
    return render_template(
        "profile/security.html",
        title="Security activity",
        events=events,
    )


@bp.route("/profile/close", methods=["GET", "POST"])
@login_required
def close_account():
    """Permanently close the account once the balance is zero."""
    errors = {}
    account = models.get_account_by_id(g.account["id"])

    if request.method == "POST":
        password = request.form.get("password", "")
        if account["balance_minor"] != 0:
            errors["form"] = (
                "Your balance needs to be zero before you can close your "
                "account. Withdraw or transfer the remaining funds first."
            )
        elif not check_password_hash(g.user["password_hash"], password):
            errors["password"] = "That password doesn't match."
        else:
            models.close_account(g.user["id"])
            session.clear()
            flash(
                "Your Mintbook account has been closed. Thank you for banking "
                "with us.",
                "info",
            )
            return redirect(url_for("auth.landing"))

    return render_template(
        "profile/close_account.html",
        title="Close account",
        errors=errors,
        balance=account["balance_minor"],
    )
