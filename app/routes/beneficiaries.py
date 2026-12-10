"""Saved beneficiaries and quick transfer shortcuts."""

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from .. import models
from ..utils import clean_text, login_required, normalize_account_number

bp = Blueprint("beneficiaries", __name__)


def _validate_beneficiary(form):
    """Validate beneficiary fields against active Mintbook accounts."""
    errors = {}
    nickname = clean_text(form.get("nickname"), 40)
    number = normalize_account_number(form.get("account_number", ""))

    if len(nickname) < 2:
        errors["nickname"] = "Give this beneficiary a short nickname."
    if not number:
        errors["account_number"] = (
            "Enter a valid 12-digit Mintbook account number."
        )
        return nickname, None, None, errors

    account = models.get_account_by_number(number)
    if account is None:
        errors["account_number"] = (
            "We couldn't find an active Mintbook account with that number."
        )
        return nickname, number, None, errors
    if account["user_id"] == g.user["id"]:
        errors["account_number"] = (
            "You can't save your own account as a beneficiary."
        )
        return nickname, number, None, errors

    user = models.get_user(account["user_id"])
    if user is None or user["is_closed"]:
        errors["account_number"] = "That Mintbook account isn't active."
        return nickname, number, None, errors

    return nickname, number, user["full_name"], errors


@bp.get("/beneficiaries")
@login_required
def index():
    """List saved beneficiaries."""
    rows = models.list_beneficiaries(g.user["id"])
    return render_template(
        "beneficiaries/list.html",
        title="Beneficiaries",
        beneficiaries=rows,
    )


@bp.route("/beneficiaries/add", methods=["GET", "POST"])
@login_required
def add():
    """Save a new beneficiary."""
    form = {
        "nickname": "",
        "account_number": clean_text(request.args.get("account", ""), 24),
    }
    errors = {}

    if request.method == "POST":
        form["nickname"] = clean_text(request.form.get("nickname"), 40)
        form["account_number"] = clean_text(
            request.form.get("account_number"), 24
        )
        nickname, number, recipient_name, errors = _validate_beneficiary(form)

        if not errors:
            try:
                models.add_beneficiary(
                    g.user["id"], nickname, number, recipient_name
                )
            except models.DuplicateBeneficiary:
                errors["account_number"] = (
                    "You've already saved this account as a beneficiary."
                )
            else:
                flash(f"{nickname} is saved and ready to receive money.", "success")
                return redirect(url_for("beneficiaries.index"))

    return render_template(
        "beneficiaries/form.html",
        title="Add beneficiary",
        form=form,
        errors=errors,
        beneficiary=None,
    )


@bp.route("/beneficiaries/<int:beneficiary_id>/edit", methods=["GET", "POST"])
@login_required
def edit(beneficiary_id):
    """Edit a saved beneficiary's nickname or account number."""
    beneficiary = models.get_beneficiary(g.user["id"], beneficiary_id)
    if beneficiary is None:
        abort(404)

    form = {
        "nickname": beneficiary["nickname"],
        "account_number": beneficiary["account_number"],
    }
    errors = {}

    if request.method == "POST":
        form["nickname"] = clean_text(request.form.get("nickname"), 40)
        form["account_number"] = clean_text(
            request.form.get("account_number"), 24
        )
        nickname, number, recipient_name, errors = _validate_beneficiary(form)

        if not errors:
            try:
                models.update_beneficiary(
                    beneficiary_id,
                    g.user["id"],
                    nickname,
                    number,
                    recipient_name,
                )
            except models.DuplicateBeneficiary:
                errors["account_number"] = (
                    "You've already saved this account as a beneficiary."
                )
            else:
                flash("Beneficiary updated.", "success")
                return redirect(url_for("beneficiaries.index"))

    return render_template(
        "beneficiaries/form.html",
        title="Edit beneficiary",
        form=form,
        errors=errors,
        beneficiary=beneficiary,
    )


@bp.post("/beneficiaries/<int:beneficiary_id>/delete")
@login_required
def delete(beneficiary_id):
    """Delete a saved beneficiary."""
    beneficiary = models.get_beneficiary(g.user["id"], beneficiary_id)
    if beneficiary is None:
        abort(404)
    models.delete_beneficiary(beneficiary_id, g.user["id"])
    flash(f"{beneficiary['nickname']} was removed from beneficiaries.", "info")
    return redirect(url_for("beneficiaries.index"))
