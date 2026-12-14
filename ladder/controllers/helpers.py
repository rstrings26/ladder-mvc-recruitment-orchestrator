"""Shared controller helpers: current user, access control, CSRF, flash-on-error."""
import secrets
from functools import wraps

from flask import abort, current_app, flash, g, redirect, request, session, url_for

from ..models.user import UserModel
from ..services.facade import PortalError


def facade():
    return current_app.extensions["facade"]


def current_user():
    if "user" not in g:
        g.user = None
        uid = session.get("uid")
        if uid:
            user = UserModel.get(uid)
            if user and user["is_active"]:
                g.user = user
            else:
                session.pop("uid", None)
    return g.user


def home_for(user):
    return url_for({"student": "student.dashboard", "employer": "employer.dashboard",
                    "admin": "admin.overview"}[user["role"]])


def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if not current_user():
            flash("Sign in to continue.", "info")
            return redirect(url_for("auth.login", next=request.path))
        return view(*a, **kw)
    return wrapped


def role_required(*roles):
    def deco(view):
        @wraps(view)
        @login_required
        def wrapped(*a, **kw):
            if current_user()["role"] not in roles:
                abort(403)
            return view(*a, **kw)
        return wrapped
    return deco


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def check_csrf():
    if request.method == "POST":
        sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
        if not sent or sent != session.get("_csrf"):
            abort(400, "Your session expired. Reload the page and try again.")


def attempt(action, success=None, category="success"):
    """Run ``action()``; flash a PortalError instead of crashing. Returns (ok, result)."""
    try:
        result = action()
    except PortalError as exc:
        flash(str(exc), "error")
        return False, None
    if success:
        flash(success, category)
    return True, result
