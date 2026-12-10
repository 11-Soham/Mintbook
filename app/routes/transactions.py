"""Transaction history, receipts, statements, insights and notifications."""

import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from math import ceil

from flask import (
    Blueprint,
    Response,
    abort,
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
    MONTH_RE,
    clean_text,
    current_month,
    decimal_to_minor,
    format_amount_plain,
    login_required,
    month_bounds,
)

bp = Blueprint("transactions", __name__)


def _parse_filter_amount(raw):
    """Parse an optional min/max filter amount."""
    text = clean_text(raw, 24).replace(",", "").replace(" ", "")
    if not text:
        return None, None
    for char in "\u20b9$\u20ac\u00a3\u00a5":
        text = text.replace(char, "")
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None, "Enter a valid amount."
    if amount < 0:
        return None, "Amount can't be negative."
    if amount.as_tuple().exponent < -2:
        return None, "Use up to 2 decimal places."
    if amount > Decimal("100000000"):
        return None, "That amount is too large for a filter."
    return decimal_to_minor(amount), None


def _history_filters(args):
    """Read and validate transaction filter query parameters."""
    filters = {
        "type": args.get("type", ""),
        "date_from": clean_text(args.get("date_from"), 10),
        "date_to": clean_text(args.get("date_to"), 10),
        "q": clean_text(args.get("q"), 80),
    }
    errors = {}

    if filters["type"] not in ("credit", "debit"):
        filters["type"] = ""

    for key, label in (("date_from", "Start date"), ("date_to", "End date")):
        value = filters[key]
        if value:
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                errors[key] = f"{label} isn't a valid date."
                filters[key] = ""

    if filters["date_from"] and filters["date_to"]:
        if filters["date_from"] > filters["date_to"]:
            errors["date_to"] = "End date must be on or after the start date."

    min_minor, min_error = _parse_filter_amount(args.get("min", ""))
    max_minor, max_error = _parse_filter_amount(args.get("max", ""))
    if min_error:
        errors["min"] = min_error
    if max_error:
        errors["max"] = max_error
    if (
        min_minor is not None
        and max_minor is not None
        and min_minor > max_minor
    ):
        errors["max"] = "Max amount must be at least the min amount."

    filters["min_minor"] = min_minor
    filters["max_minor"] = max_minor
    filters["min_raw"] = clean_text(args.get("min"), 24)
    filters["max_raw"] = clean_text(args.get("max"), 24)
    return filters, errors


def _filter_args(filters):
    """Rebuild query args from validated filters (for export/pagination)."""
    args = {}
    if filters.get("type"):
        args["type"] = filters["type"]
    if filters.get("date_from"):
        args["date_from"] = filters["date_from"]
    if filters.get("date_to"):
        args["date_to"] = filters["date_to"]
    if filters.get("min_raw"):
        args["min"] = filters["min_raw"]
    if filters.get("max_raw"):
        args["max"] = filters["max_raw"]
    if filters.get("q"):
        args["q"] = filters["q"]
    return args


@bp.get("/transactions")
@login_required
def index():
    """Filterable, paginated transaction history."""
    filters, filter_errors = _history_filters(request.args)
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1

    per_page = current_app.config["TRANSACTIONS_PER_PAGE"]
    rows, total = models.list_transactions(
        g.account["id"], filters, page=page, per_page=per_page
    )
    pages = max(1, ceil(total / per_page))
    if page > pages and total:
        target = request.args.to_dict()
        target["page"] = pages
        return redirect(url_for("transactions.index", **target))

    return render_template(
        "transactions/list.html",
        title="Transactions",
        transactions=rows,
        total=total,
        page=page,
        pages=pages,
        per_page=per_page,
        filters=filters,
        filter_errors=filter_errors,
        export_args=_filter_args(filters),
    )


@bp.get("/transactions/export")
@login_required
def export_csv():
    """Download the filtered transaction history as CSV."""
    filters, _errors = _history_filters(request.args)
    rows, _total = models.list_transactions(
        g.account["id"], filters, limit=100000
    )

    def safe(value):
        text = "" if value is None else str(value)
        if text.startswith(("=", "+", "-", "@")):
            return "'" + text
        return text

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "Date",
            "Reference",
            "Description",
            "Type",
            "Category",
            "Amount",
            "Balance",
            "Status",
            "Note",
        ]
    )
    for tx in rows:
        amount = format_amount_plain(tx["amount_minor"])
        if tx["type"] == "debit":
            amount = "-" + amount
        writer.writerow(
            [
                tx["created_at"],
                safe(tx["reference"]),
                safe(tx["description"]),
                tx["type"].title(),
                safe(tx["category"] or ""),
                amount,
                format_amount_plain(tx["balance_after_minor"]),
                tx["status"].title(),
                safe(tx["note"] or ""),
            ]
        )

    filename = f"mintbook-transactions-{date.today():%Y%m%d}.csv"
    return Response(
        "\ufeff" + buffer.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@bp.get("/transactions/<reference>")
@login_required
def receipt(reference):
    """Show a printable receipt for one transaction."""
    transaction = models.get_transaction_by_reference(
        g.account["id"], reference
    )
    if transaction is None:
        abort(404)
    return render_template(
        "transactions/receipt.html",
        title="Receipt",
        transaction=transaction,
        is_new=request.args.get("new") == "1",
    )


def _shift_month(month, offset):
    """Move a YYYY-MM string by a number of months."""
    parsed = datetime.strptime(month, "%Y-%m")
    index = parsed.year * 12 + parsed.month - 1 + offset
    year, month_number = divmod(index, 12)
    return f"{year:04d}-{month_number + 1:02d}"


@bp.get("/statements")
@login_required
def statements():
    """Monthly statement with a clean print layout."""
    month = request.args.get("month", current_month())
    if not MONTH_RE.match(month):
        month = current_month()
    start, end = month_bounds(month)

    totals = models.month_totals(g.account["id"], start, end)
    opening = models.balance_before(g.account["id"], start)
    closing = opening + totals["credits"] - totals["debits"]
    rows, _total = models.list_transactions(
        g.account["id"],
        {"date_from": start, "date_to": end},
        limit=100000,
    )
    rows = list(reversed(rows))

    return render_template(
        "transactions/statements.html",
        title="Statements",
        month=month,
        start=start,
        end=end,
        totals=totals,
        opening=opening,
        closing=closing,
        transactions=rows,
        prev_month=_shift_month(month, -1),
        next_month=_shift_month(month, 1),
        current=current_month(),
    )


@bp.get("/insights")
@login_required
def insights():
    """Spending breakdown by category for a chosen month."""
    month = request.args.get("month", current_month())
    if not MONTH_RE.match(month):
        month = current_month()
    start, end = month_bounds(month)

    totals = models.month_totals(g.account["id"], start, end)
    raw_categories = models.category_totals(g.account["id"], start, end)
    total_out = totals["debits"]

    categories = []
    for row in raw_categories:
        percent = round(row["total"] * 100 / total_out) if total_out else 0
        categories.append(
            {
                "name": row["category"],
                "total": row["total"],
                "count": row["count"],
                "percent": percent,
                "slug": (row["category"] or "Other").lower(),
            }
        )

    start_date = date.fromisoformat(start)
    end_date = date.fromisoformat(end)
    if month == current_month():
        elapsed_days = max(1, date.today().day)
    else:
        elapsed_days = (end_date - start_date).days + 1
    average_daily = total_out // elapsed_days if elapsed_days else 0

    return render_template(
        "transactions/insights.html",
        title="Spending insights",
        month=month,
        totals=totals,
        categories=categories,
        top_category=categories[0] if categories else None,
        average_daily=average_daily,
        start=start,
        end=end,
        prev_month=_shift_month(month, -1),
        next_month=_shift_month(month, 1),
        current=current_month(),
    )


@bp.get("/notifications")
@login_required
def notifications():
    """List in-app notifications."""
    rows = models.list_notifications(g.user["id"], limit=100)
    return render_template(
        "notifications.html",
        title="Notifications",
        notifications=rows,
    )


@bp.post("/notifications/read")
@login_required
def mark_notifications_read():
    """Mark every notification as read."""
    models.mark_all_notifications_read(g.user["id"])
    flash("All caught up. Notifications marked as read.", "success")
    return redirect(url_for("transactions.notifications"))
