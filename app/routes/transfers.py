"""Transfers: details, review, confirmation and success."""

import hmac
import secrets
import time

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from .. import models
from ..utils import (
    CATEGORIES,
    clean_text,
    decimal_to_minor,
    format_money,
    login_required,
    normalize_account_number,
    parse_amount,
)

bp = Blueprint("transfers", __name__)

PENDING_KEY = "pending_transfer"
PENDING_TTL_SECONDS = 15 * 60


def _recipient_details(account_number):
    """Return (recipient_account, recipient_user) or (None, None)."""
    account = models.get_account_by_number(account_number)
    if account is None:
        return None, None
    user = models.get_user(account["user_id"])
    if user is None or user["is_closed"]:
        return None, None
    return account, user


def _clear_pending():
    session.pop(PENDING_KEY, None)


def _daily_context():
    """Return remaining allowance and percentage used for the UI."""
    remaining = models.daily_transfer_remaining(g.account["id"])
    limit_minor = decimal_to_minor(current_app.config["DAILY_TRANSFER_LIMIT"])
    used_percent = (
        min(100, int((limit_minor - remaining) * 100 / limit_minor))
        if limit_minor
        else 0
    )
    return remaining, used_percent


def _pending_transfer():
    """Return a still-valid pending transfer, clearing stale ones."""
    pending = session.get(PENDING_KEY)
    if not pending:
        return None
    if time.time() - int(pending.get("created_at", 0)) > PENDING_TTL_SECONDS:
        _clear_pending()
        return None
    return pending


@bp.route("/transfer", methods=["GET", "POST"])
@login_required
def form():
    """Collect transfer details or prefill them from a beneficiary."""
    form = {
        "account_number": clean_text(request.args.get("account", ""), 24),
        "amount": clean_text(request.args.get("amount", ""), 24),
        "note": clean_text(request.args.get("note", ""), 140),
        "category": request.args.get("category", "Other"),
    }
    if form["category"] not in CATEGORIES:
        form["category"] = "Other"
    errors = {}
    prefilled_name = None

    if form["account_number"]:
        number = normalize_account_number(form["account_number"])
        if number:
            recipient, recipient_user = _recipient_details(number)
            if recipient and recipient["user_id"] != g.user["id"]:
                prefilled_name = recipient_user["full_name"]
                form["account_number"] = number

    if request.method == "POST":
        form["account_number"] = clean_text(
            request.form.get("account_number"), 24
        )
        form["amount"] = clean_text(request.form.get("amount"), 24)
        form["note"] = clean_text(request.form.get("note"), 140)
        form["category"] = request.form.get("category", "Other")

        number = normalize_account_number(form["account_number"])
        amount_minor, amount_error = parse_amount(form["amount"])

        if not number:
            errors["account_number"] = (
                "Enter a valid 12-digit Mintbook account number."
            )
        if amount_error:
            errors["amount"] = amount_error
        if form["category"] not in CATEGORIES:
            errors["category"] = "Choose a category for this transfer."
        if len(form["note"]) > 140:
            errors["note"] = "Keep your note under 140 characters."

        recipient = None
        recipient_user = None
        if number:
            recipient, recipient_user = _recipient_details(number)
            if recipient is None:
                errors["account_number"] = (
                    "We couldn't find an active Mintbook account with that "
                    "number. Check the digits and try again."
                )
            elif recipient["user_id"] == g.user["id"]:
                errors["account_number"] = (
                    "You can't transfer money to your own account."
                )
            else:
                form["account_number"] = number
                prefilled_name = recipient_user["full_name"]

        if not errors:
            remaining = models.daily_transfer_remaining(g.account["id"])
            if amount_minor > remaining:
                errors["amount"] = (
                    "That would go over your daily transfer limit. You can "
                    f"send up to {format_money(remaining)} more today."
                )

        if not errors:
            session[PENDING_KEY] = {
                "account_number": number,
                "amount_minor": amount_minor,
                "note": form["note"],
                "category": form["category"],
                "created_at": int(time.time()),
                "nonce": secrets.token_urlsafe(16),
            }
            return redirect(url_for("transfers.review"))

    beneficiaries = models.list_beneficiaries(g.user["id"])[:4]
    remaining, used_percent = _daily_context()
    return render_template(
        "transfers/form.html",
        title="Send money",
        form=form,
        errors=errors,
        prefilled_name=prefilled_name,
        beneficiaries=beneficiaries,
        daily_remaining=remaining,
        daily_used_percent=used_percent,
    )


@bp.get("/transfer/review")
@login_required
def review():
    """Show the recipient and amount before anything is moved."""
    pending = _pending_transfer()
    if pending is None:
        flash("Start a new transfer to continue.", "info")
        return redirect(url_for("transfers.form"))

    recipient, recipient_user = _recipient_details(
        pending["account_number"]
    )
    if recipient is None:
        _clear_pending()
        flash(
            "That recipient is no longer available. Please start again.",
            "error",
        )
        return redirect(url_for("transfers.form"))

    if recipient["user_id"] == g.user["id"]:
        _clear_pending()
        flash("You can't transfer money to your own account.", "error")
        return redirect(url_for("transfers.form"))

    threshold_minor = decimal_to_minor(
        current_app.config["TRANSFER_PASSWORD_THRESHOLD"]
    )
    return _render_review(pending, recipient, recipient_user, threshold_minor)


@bp.post("/transfer/review")
@login_required
def review_post():
    """Accept the review form and move to password confirmation."""
    pending = _pending_transfer()
    if pending is None:
        flash("Start a new transfer to continue.", "info")
        return redirect(url_for("transfers.form"))

    nonce = request.form.get("nonce", "")
    if not hmac.compare_digest(nonce, pending.get("nonce", "")):
        flash("That review expired. Please start the transfer again.", "error")
        _clear_pending()
        return redirect(url_for("transfers.form"))

    recipient, recipient_user = _recipient_details(
        pending["account_number"]
    )
    if recipient is None:
        _clear_pending()
        flash("That recipient is no longer available.", "error")
        return redirect(url_for("transfers.form"))

    threshold_minor = decimal_to_minor(
        current_app.config["TRANSFER_PASSWORD_THRESHOLD"]
    )
    requires_password = pending["amount_minor"] > threshold_minor
    password = request.form.get("password", "")

    if requires_password and not check_password_hash(
        g.user["password_hash"], password
    ):
        return _render_review(
            pending,
            recipient,
            recipient_user,
            threshold_minor,
            errors={"password": "That password doesn't match. Try again."},
        )

    if models.daily_transfer_remaining(g.account["id"]) < pending[
        "amount_minor"
    ]:
        _clear_pending()
        flash("This transfer would exceed your daily limit.", "error")
        return redirect(url_for("transfers.form"))

    try:
        out_tx, _in_tx = models.transfer_funds(
            g.account["id"],
            recipient["id"],
            pending["amount_minor"],
            sender_name=g.user["full_name"],
            recipient_name=recipient_user["full_name"],
            note=pending["note"] or None,
            category=pending["category"],
        )
    except models.InsufficientFunds:
        _clear_pending()
        flash(
            "That's more than your available balance. Please try a smaller "
            "amount.",
            "error",
        )
        return redirect(url_for("transfers.form"))
    except models.DailyLimitExceeded:
        _clear_pending()
        flash("That transfer would exceed your daily limit.", "error")
        return redirect(url_for("transfers.form"))
    except ValueError as exc:
        _clear_pending()
        flash(str(exc), "error")
        return redirect(url_for("transfers.form"))

    _clear_pending()
    flash(f"Money sent to {recipient_user['full_name']}.", "success")
    return redirect(
        url_for("transfers.success", ref=out_tx["reference"])
    )


@bp.post("/transfer/cancel")
@login_required
def cancel():
    """Discard a pending transfer."""
    _clear_pending()
    flash("Transfer cancelled. Nothing was moved.", "info")
    return redirect(url_for("transfers.form"))


@bp.get("/transfer/success")
@login_required
def success():
    """Confirmation screen after a completed transfer."""
    reference = request.args.get("ref", "")
    transaction = models.get_transaction_by_reference(
        g.account["id"], reference
    )
    if transaction is None or transaction["kind"] != "transfer_out":
        abort(404)
    return render_template(
        "transfers/success.html",
        title="Transfer sent",
        transaction=transaction,
    )


def _render_review(pending, recipient, recipient_user, threshold_minor,
                   errors=None):
    requires_password = pending["amount_minor"] > threshold_minor
    remaining, used_percent = _daily_context()
    return render_template(
        "transfers/review.html",
        title="Review transfer",
        pending=pending,
        recipient=recipient,
        recipient_user=recipient_user,
        requires_password=requires_password,
        threshold_minor=threshold_minor,
        daily_remaining=remaining,
        daily_used_percent=used_percent,
        errors=errors or {},
    )
