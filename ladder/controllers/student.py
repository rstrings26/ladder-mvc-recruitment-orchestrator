"""Student area: dashboard, applying, saved listings, profile."""
from flask import Blueprint, redirect, render_template, request, url_for

from ..models.application import ApplicationModel
from ..models.interview import TIMEZONES, InterviewModel, display_datetime
from ..models.internship import InternshipModel
from ..models.profile_fields import STUDENT_FIELDS
from .helpers import attempt, current_user, facade, role_required

bp = Blueprint("student", __name__, url_prefix="/student")


@bp.route("")
@role_required("student")
def dashboard():
    data = facade().student_dashboard(current_user())
    for application in data["apps"]:
        interview = InterviewModel.for_application(application["id"])
        if interview:
            interview["starts_display"] = display_datetime(interview["starts_at_utc"], interview["timezone"])
            interview["ends_display"] = display_datetime(interview["ends_at_utc"], interview["timezone"])
            interview["timezone_label"] = TIMEZONES[interview["timezone"]][1]
        application["interview"] = interview
    return render_template("student/dashboard.html", **data)


@bp.route("/saved")
@role_required("student")
def saved():
    user = current_user()
    items = [dict(r) for r in InternshipModel.saved_for(user["id"])]
    return render_template("student/saved.html", items=items, saved={i["id"] for i in items})


@bp.route("/profile", methods=["GET", "POST"])
@role_required("student")
def profile():
    user = current_user()
    if request.method == "POST":
        ok, _ = attempt(lambda: facade().save_student_profile(user["id"], request.form, request.files.get("resume")),
                        "Profile saved.")
        if ok:
            return redirect(url_for("student.profile"))
    return render_template("student/profile.html", fields=STUDENT_FIELDS)


@bp.route("/apply/<int:iid>", methods=["POST"])
@role_required("student")
def apply(iid):
    ok, _ = attempt(lambda: facade().apply(current_user(), iid, request.form.get("cover_letter")),
                    "Application sent. Track it from your dashboard.")
    return redirect(url_for("student.dashboard") if ok else url_for("public.detail", iid=iid))


@bp.route("/save/<int:iid>", methods=["POST"])
@role_required("student")
def save(iid):
    ok, now_saved = attempt(lambda: facade().toggle_saved(current_user(), iid))
    return redirect(request.form.get("back") or url_for("public.detail", iid=iid))


@bp.route("/applications/<int:aid>/<target>", methods=["POST"])
@role_required("student")
def act(aid, target):
    attempt(lambda: facade().change_application_status(current_user(), aid, target),
            "Application updated.")
    return redirect(url_for("student.dashboard"))
