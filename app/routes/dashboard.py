"""Dashboard and virtual money in/out routes."""

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from .. import models
from ..utils import (
    CATEGORIES,
    clean_text,
    current_month,
    decimal_to_minor,
    login_required,
    month_bounds,
    parse_amount,
)

bp = Blueprint("dashboard", __name__)


@bp.get("/dashboard")
@login_required
def index():
    """Overview of balance, monthly activity and recent transactions."""
    account = g.account
    month = current_month()
    start, end = month_bounds(month)
    totals = models.month_totals(account["id"], start, end)
    recent = models.recent_transactions(account["id"], limit=5)
    recent_notifications = models.list_notifications(g.user["id"], limit=3)
    categories = models.category_totals(account["id"], start, end)
    top_category = categories[0] if categories else None

    scale = max(totals["credits"], totals["debits"], 1)
    bars = {
        "credits": int(totals["credits"] * 100 / scale),
        "debits": int(totals["debits"] * 100 / scale),
    }
    limit_minor = decimal_to_minor(
        current_app.config["DAILY_TRANSFER_LIMIT"]
    )
    daily_remaining = models.daily_transfer_remaining(account["id"])
    used_percent = (
        min(100, int((limit_minor - daily_remaining) * 100 / limit_minor))
        if limit_minor
        else 0
    )

    return render_template(
        "dashboard.html",
        title="Dashboard",
        month=month,
        totals=totals,
        recent=recent,
        recent_notifications=recent_notifications,
        bars=bars,
        top_category=top_category,
        daily_remaining=daily_remaining,
        daily_limit_minor=limit_minor,
        daily_used_percent=used_percent,
    )


@bp.route("/deposit", methods=["GET", "POST"])
@login_required
def deposit():
    """Add virtual money to the signed-in account."""
    form = {"amount": "", "note": ""}
    errors = {}

    if request.method == "POST":
        form["amount"] = clean_text(request.form.get("amount"), 24)
        form["note"] = clean_text(request.form.get("note"), 140)
        amount_minor, amount_error = parse_amount(form["amount"])

        if amount_error:
            errors["amount"] = amount_error
        elif len(form["note"]) > 140:
            errors["note"] = "Keep your note under 140 characters."

        if not errors:
            tx = models.deposit_funds(
                g.account["id"], amount_minor, note=form["note"] or None
            )
            flash(
                "Deposit successful. The money is in your account.",
                "success",
            )
            return redirect(
                url_for(
                    "transactions.receipt",
                    reference=tx["reference"],
                    new="1",
                )
            )

    return render_template(
        "money/deposit.html",
        title="Deposit money",
        form=form,
        errors=errors,
    )


@bp.route("/withdraw", methods=["GET", "POST"])
@login_required
def withdraw():
    """Withdraw virtual money with a category and balance check."""
    form = {"amount": "", "note": "", "category": "Other"}
    errors = {}

    if request.method == "POST":
        form["amount"] = clean_text(request.form.get("amount"), 24)
        form["note"] = clean_text(request.form.get("note"), 140)
        form["category"] = request.form.get("category", "Other")
        amount_minor, amount_error = parse_amount(form["amount"])

        if amount_error:
            errors["amount"] = amount_error
        if form["category"] not in CATEGORIES:
            errors["category"] = "Choose a category for this withdrawal."
        if amount_minor and amount_minor > g.account["balance_minor"]:
            errors["amount"] = (
                "That's more than your available balance. Try a smaller amount."
            )

        if not errors:
            try:
                tx = models.withdraw_funds(
                    g.account["id"],
                    amount_minor,
                    note=form["note"] or None,
                    category=form["category"],
                )
            except models.InsufficientFunds:
                errors["amount"] = (
                    "That's more than your available balance. Try a smaller amount."
                )
            else:
                flash("Withdrawal complete. The money is on its way.", "success")
                return redirect(
                    url_for(
                        "transactions.receipt",
                        reference=tx["reference"],
                        new="1",
                    )
                )

    return render_template(
        "money/withdraw.html",
        title="Withdraw money",
        form=form,
        errors=errors,
    )
