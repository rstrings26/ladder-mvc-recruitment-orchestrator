"""Registration, sign-in and sign-out."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from ..models.profile_fields import EMPLOYER_FIELDS, EMPLOYER_STEPS, STUDENT_FIELDS, STUDENT_STEPS
from ..services.facade import PortalError
from .helpers import attempt, current_user, facade, home_for

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(home_for(current_user()))
    if request.method == "POST":
        ok, user = attempt(lambda: facade().authenticate(request.form.get("email"), request.form.get("password")))
        if ok:
            session.clear()
            session["uid"] = user["id"]
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else home_for(user))
    return render_template("auth/login.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user():
        return redirect(home_for(current_user()))
    role = request.args.get("role")
    if role not in ("student", "employer"):
        return render_template("auth/choose.html")
    student = role == "student"
    start = 1
    if request.method == "POST":
        try:
            uid = facade().sign_up(role, request.form, request.files.get("resume"))
        except PortalError as exc:
            flash(str(exc), "error")
            start = exc.step
        else:
            session.clear()
            session["uid"] = uid
            session["celebrate"] = True          # shown once, on the next page
            return redirect(url_for("public.home" if student else "employer.dashboard"))
    return render_template("auth/register.html", role=role, start=start,
                           steps=STUDENT_STEPS if student else EMPLOYER_STEPS,
                           fields=STUDENT_FIELDS if student else EMPLOYER_FIELDS)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You are signed out.", "info")
    return redirect(url_for("public.home"))
