"""Employer area: postings, applicants and company profile."""
from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from ..models.application import ApplicationModel
from ..models.interview import (TIMEZONES, InterviewModel, display_datetime,
                                local_input_value, parse_local_datetime)
from ..models.internship import CATEGORIES, MODES, InternshipModel
from ..models.application_state import STATES
from ..models.profile_fields import EMPLOYER_FIELDS
from .helpers import attempt, current_user, facade, role_required

bp = Blueprint("employer", __name__, url_prefix="/employer")


def _own(iid):
    item = InternshipModel.get(iid)
    if not item or item["employer_id"] != current_user()["id"]:
        abort(404)
    return item


@bp.route("")
@role_required("employer")
def dashboard():
    return render_template("employer/dashboard.html", celebrate=session.pop("celebrate", False),
                           **facade().employer_dashboard(current_user()))


@bp.route("/internships/new", methods=["GET", "POST"])
@role_required("employer")
def new():
    if request.method == "POST":
        ok, iid = attempt(lambda: facade().post_internship(current_user(), request.form),
                          "Internship published.")
        if ok:
            return redirect(url_for("employer.applicants", iid=iid))
    return render_template("employer/form.html", item=request.form, categories=CATEGORIES, modes=MODES, editing=False)


@bp.route("/internships/<int:iid>/edit", methods=["GET", "POST"])
@role_required("employer")
def edit(iid):
    # The edit template uses mapping .get() access, which sqlite3.Row lacks.
    item = dict(_own(iid))
    if request.method == "POST":
        ok, _ = attempt(lambda: facade().update_internship(current_user(), iid, request.form), "Changes saved.")
        if ok:
            return redirect(url_for("employer.dashboard"))
        item = request.form
    return render_template("employer/form.html", item=item, categories=CATEGORIES, modes=MODES, editing=True, iid=iid)


@bp.route("/internships/<int:iid>/status/<status>", methods=["POST"])
@role_required("employer")
def set_status(iid, status):
    attempt(lambda: facade().set_internship_status(current_user(), iid, status),
            "Listing reopened." if status == "open" else "Listing closed.")
    return redirect(request.form.get("back") or url_for("employer.dashboard"))


@bp.route("/internships/<int:iid>/delete", methods=["POST"])
@role_required("employer")
def delete(iid):
    attempt(lambda: facade().delete_internship(current_user(), iid), "Internship deleted.")
    return redirect(url_for("employer.dashboard"))


@bp.route("/internships/<int:iid>/applicants")
@role_required("employer")
def applicants(iid):
    item = _own(iid)
    status = request.args.get("status", "")
    apps = ApplicationModel.for_internship(iid, status if status in STATES else "")
    all_apps = ApplicationModel.for_internship(iid)
    counts = {}
    for a in all_apps:
        counts[a["status"]] = counts.get(a["status"], 0) + 1
    return render_template("employer/applicants.html", i=item, apps=apps, counts=counts, total=len(all_apps),
                           status=status, states=STATES)


@bp.route("/applications/<int:aid>")
@role_required("employer")
def application(aid):
    app = ApplicationModel.get(aid)
    if not app or app["employer_id"] != current_user()["id"]:
        abort(404)
    interview = InterviewModel.for_application(aid)
    if interview:
        interview["starts_local"] = local_input_value(interview["starts_at_utc"], interview["timezone"])
        interview["ends_local"] = local_input_value(interview["ends_at_utc"], interview["timezone"])
    return render_template("employer/application.html", a=app, interview=interview, timezones=TIMEZONES)


@bp.route("/applications/<int:aid>/schedule-interview", methods=["POST"])
@role_required("employer")
def schedule_interview(aid):
    app = ApplicationModel.get(aid)
    if not app or app["employer_id"] != current_user()["id"]:
        abort(404)
    if app["status"] not in ("shortlisted", "interview"):
        flash("Shortlist the applicant before scheduling an interview.", "error")
        return redirect(url_for("employer.application", aid=aid))
    try:
        zone_name = request.form.get("timezone", "")
        starts = parse_local_datetime(request.form.get("starts_at", ""), zone_name)
        ends = parse_local_datetime(request.form.get("ends_at", ""), zone_name)
        if starts <= datetime.now(timezone.utc):
            raise ValueError("Choose a future interview start time.")
        if ends <= starts:
            raise ValueError("The end time must be after the start time.")
        if ends - starts > timedelta(hours=8):
            raise ValueError("Interview duration cannot exceed 8 hours.")
        location = (request.form.get("location") or "").strip()[:300]
        notes = (request.form.get("notes") or "").strip()[:500]
        previous = InterviewModel.for_application(aid)
        interview = InterviewModel.schedule(aid, starts.isoformat(), ends.isoformat(), zone_name, location, notes)
        starts_display = display_datetime(interview["starts_at_utc"], zone_name)
        ends_display = display_datetime(interview["ends_at_utc"], zone_name)
        action = "updated" if previous else "scheduled"
        facade().bus.publish(
            "interview_scheduled", application_id=aid, student_id=app["student_id"],
            employer_id=app["employer_id"], title=app["title"], action=action,
            starts_display=starts_display, ends_display=ends_display,
            timezone_label=TIMEZONES[zone_name][1], location=location, notes=notes)
        flash(f"Interview {action}. The student has been notified.", "success")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("employer.application", aid=aid))


@bp.route("/applications/<int:aid>/<target>", methods=["POST"])
@role_required("employer")
def act(aid, target):
    ok, state = attempt(lambda: facade().change_application_status(current_user(), aid, target,
                                                                   request.form.get("note", "")))
    if ok:
        from flask import flash
        flash(f"Application moved to “{state.label}”.", "success")
    return redirect(url_for("employer.application", aid=aid))


@bp.route("/company", methods=["GET", "POST"])
@role_required("employer")
def company():
    if request.method == "POST":
        ok, _ = attempt(lambda: facade().save_employer_profile(current_user()["id"], request.form), "Company profile saved.")
        if ok:
            return redirect(url_for("employer.company"))
    return render_template("employer/company.html", fields=EMPLOYER_FIELDS)
