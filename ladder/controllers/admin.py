"""Admin area: oversight of employers, listings, users and the audit trail."""
from flask import Blueprint, redirect, render_template, request, url_for

from ..models.application import AuditModel
from ..models.internship import InternshipModel
from ..models.user import UserModel
from .helpers import attempt, current_user, facade, role_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


def _back(default):
    nxt = request.form.get("back") or ""
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for(default))


@bp.route("")
@role_required("admin")
def overview():
    return render_template("admin/overview.html", **facade().admin_dashboard())


@bp.route("/employers")
@role_required("admin")
def employers():
    q = request.args.get("q", "")
    return render_template("admin/employers.html", rows=UserModel.list("employer", q), q=q)


@bp.route("/employers/<int:uid>/<decision>", methods=["POST"])
@role_required("admin")
def decide(uid, decision):
    approved = decision == "approve"
    attempt(lambda: facade().set_employer_approval(current_user(), uid, approved),
            "Employer approved." if approved else "Approval withdrawn.")
    return _back("admin.employers")


@bp.route("/internships")
@role_required("admin")
def internships():
    q = request.args.get("q", "")
    return render_template("admin/internships.html", rows=InternshipModel.all_for_admin(q), q=q)


@bp.route("/internships/<int:iid>/<status>", methods=["POST"])
@role_required("admin")
def internship_status(iid, status):
    attempt(lambda: facade().set_internship_status(current_user(), iid, status), "Listing updated.")
    return _back("admin.internships")


@bp.route("/users")
@role_required("admin")
def users():
    role, q = request.args.get("role", ""), request.args.get("q", "")
    return render_template("admin/users.html", rows=UserModel.list(role or None, q), role=role, q=q)


@bp.route("/users/<int:uid>/<state>", methods=["POST"])
@role_required("admin")
def user_state(uid, state):
    attempt(lambda: facade().set_user_active(current_user(), uid, state == "activate"),
            "Account activated." if state == "activate" else "Account deactivated.")
    return _back("admin.users")


@bp.route("/audit")
@role_required("admin")
def audit():
    return render_template("admin/audit.html", rows=AuditModel.recent(150))
