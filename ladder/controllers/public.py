"""Public pages: browse/search, internship detail, notifications, resumes."""
import os
from datetime import datetime, timezone

from flask import Blueprint, Response, abort, redirect, render_template, request, send_file, session

from ..models.application import NotificationModel
from ..models.application import ApplicationModel
from ..models.interview import InterviewModel
from ..models.internship import CATEGORIES, MODES, InternshipModel, split_skills
from .helpers import current_user, facade, login_required

bp = Blueprint("public", __name__)


@bp.route("/")
def home():
    user = current_user()
    student = user if user and user["role"] == "student" else None
    items = facade().search(request.args, student)
    saved = InternshipModel.saved_ids(user["id"]) if student else set()
    return render_template(
        "home.html", celebrate=bool(student) and session.pop("celebrate", False), items=items, saved=saved, args=request.args, categories=CATEGORIES, modes=MODES,
        closing=InternshipModel.closing_soon(3), filtered=any(request.args.get(k) for k in
                                                           ("q", "category", "mode", "location", "min_stipend")))


@bp.route("/internships/<int:iid>")
def detail(iid):
    item = facade().detail(iid, current_user())
    user = current_user()
    can_see = item and (item["status"] != "removed" or (user and user["role"] == "admin")
                        or (user and user["id"] == item["employer_id"]))
    if not can_see:
        abort(404)
    return render_template("detail.html", i=item, skills=split_skills(item["skills"]))


@bp.route("/notifications")
@login_required
def notifications():
    user = current_user()
    items = NotificationModel.for_user(user["id"])
    return render_template("notifications.html", items=items)


@bp.route("/notifications/read", methods=["POST"])
@login_required
def mark_read():
    NotificationModel.mark_all_read(current_user()["id"])
    return redirect("/notifications")


@bp.route("/notifications/<int:nid>/open")
@login_required
def open_notification(nid):
    row = NotificationModel.open(current_user()["id"], nid)
    if not row:
        abort(404)
    return redirect(row["link"] or "/notifications")


@bp.route("/resume/<int:student_id>")
@login_required
def resume(student_id):
    path = facade().resume_path_for(current_user(), student_id)
    if not path or not os.path.exists(path):
        abort(404)
    return send_file(path, mimetype="application/pdf", as_attachment=False,
                     download_name="resume.pdf", conditional=True)


def _ics_escape(value):
    return (str(value or "").replace("\\", "\\\\").replace("\r\n", "\n")
            .replace("\r", "\n").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;"))


@bp.route("/interviews/<int:interview_id>/calendar.ics")
@login_required
def interview_calendar(interview_id):
    user = current_user()
    interview = InterviewModel.get(interview_id)
    if not interview:
        abort(404)
    app = ApplicationModel.get(interview["application_id"])
    if not app or not (user["role"] == "admin"
                       or (user["role"] == "student" and user["id"] == app["student_id"])
                       or (user["role"] == "employer" and user["id"] == app["employer_id"])):
        abort(404)

    def ics_time(value):
        return datetime.fromisoformat(value).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    description = f"Company: {app['company']}\nPosition: {app['title']}"
    if interview["notes"]:
        description += f"\n\n{interview['notes']}"
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Ladder Portal//Interview Calendar//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "BEGIN:VEVENT",
        f"UID:ladder-interview-{interview['id']}@ladder-portal",
        f"DTSTAMP:{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{ics_time(interview['starts_at_utc'])}",
        f"DTEND:{ics_time(interview['ends_at_utc'])}",
        f"SUMMARY:{_ics_escape('Interview: ' + app['title'])}",
        f"DESCRIPTION:{_ics_escape(description)}",
        f"LOCATION:{_ics_escape(interview['location'])}",
        f"ORGANIZER:MAILTO:{app['employer_email']}",
        f"ATTENDEE;RSVP=FALSE:MAILTO:{app['student_email']}",
        "END:VEVENT", "END:VCALENDAR", "",
    ]
    response = Response("\r\n".join(lines), content_type="text/calendar; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="interview-{interview_id}.ics"'
    return response
