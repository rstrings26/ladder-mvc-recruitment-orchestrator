"""Ladder - Student Career & Internship Portal.

Architecture: MVC (Model-View-Controller) served by Flask.

    models/       Model       data + rules      (SQLite, domain objects, State classes)
    views/        View        Jinja templates, CSS, JS
    controllers/  Controller  Flask blueprints  (HTTP in -> facade call -> view out)
    services/     helpers     Facade, EventBus + Observers used by the controllers
"""
import os
from datetime import date, datetime, timezone

from flask import Flask, render_template, request

from .controllers import admin, auth, employer, public, student
from .controllers.helpers import check_csrf, csrf_token, current_user
from .models.application import NotificationModel
from .models.application_state import STATES
from .models.database import Database
from .models.internship import split_skills
from .services.events import EventBus
from .services.facade import PortalFacade
from .services.observers import register_observers

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def create_app(db_path=None, testing=False):
    # On a host like Railway, data must live on the attached volume to survive redeploys.
    hosted = bool(os.environ.get("RAILWAY_ENVIRONMENT_NAME"))
    instance = (os.environ.get("LADDER_DATA_DIR") or os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
                or os.path.join(ROOT, "instance"))
    if hosted and not os.environ.get("LADDER_SECRET"):
        raise RuntimeError("Set the LADDER_SECRET variable to a long random string before deploying.")
    if hosted and not (os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") or os.environ.get("LADDER_DATA_DIR")):
        print("WARNING: no volume attached. All data will be lost on the next redeploy.", flush=True)
    os.makedirs(instance, exist_ok=True)
    app = Flask(__name__, template_folder="views/templates", static_folder="views/static")
    app.config.update(
        SECRET_KEY=os.environ.get("LADDER_SECRET", "dev-only-secret-change-me"),
        TESTING=testing,
        MAX_CONTENT_LENGTH=3 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=hosted,
    )

    Database.configure(db_path or os.path.join(instance, "ladder.db"))      # Singleton
    bus = EventBus()                                                        # Observer subject
    mail = register_observers(bus, os.path.join(instance, "outbox.log"), enable_email=not testing)
    app.config["EMAIL_ON"] = mail.enabled
    app.extensions["facade"] = PortalFacade(
        bus, os.path.join(os.path.dirname(db_path) if db_path else instance, "uploads"))  # Facade

    for module in (public, auth, student, employer, admin):
        app.register_blueprint(module.bp)

    app.before_request(check_csrf)
    _register_template_helpers(app)
    _register_error_pages(app)

    if not testing and not Database.instance().one("SELECT 1 FROM users LIMIT 1"):
        if hosted and not os.environ.get("LADDER_ADMIN_PASSWORD"):
            raise RuntimeError("Set the LADDER_ADMIN_PASSWORD variable: the default admin password is public.")
        from .seed import seed
        seed(app.extensions["facade"])
    if not testing:                       # also covers databases made before resumes were required
        from .seed import add_demo_resumes
        add_demo_resumes(app.extensions["facade"])
    return app


def _register_template_helpers(app):
    @app.context_processor
    def inject():
        user = current_user()
        return {
            "me": user,
            "csrf_token": csrf_token,
            "unread": NotificationModel.unread_count(user["id"]) if user else 0,
            "STATES": STATES,
            "today": date.today(),
        }

    @app.template_filter("pkr")
    def pkr(v):
        return "Unpaid" if not v else f"PKR {int(v):,}"

    @app.template_filter("fdate")
    def fdate(v):
        try:
            d = datetime.fromisoformat(str(v)) if " " in str(v) else date.fromisoformat(str(v))
            return d.strftime("%d %b %Y")
        except ValueError:
            return v

    @app.template_filter("ago")
    def ago(v):
        try:
            delta = datetime.now(timezone.utc).replace(tzinfo=None) - datetime.fromisoformat(str(v))
        except ValueError:
            return v
        s = int(delta.total_seconds())
        if s < 60:
            return "just now"
        if s < 3600:
            return f"{s // 60} min ago"
        if s < 86400:
            return f"{s // 3600} h ago"
        if s < 86400 * 14:
            return f"{s // 86400} d ago"
        return datetime.fromisoformat(str(v)).strftime("%d %b %Y")

    @app.template_filter("daysleft")
    def daysleft(v):
        return (date.fromisoformat(str(v)) - date.today()).days

    app.jinja_env.filters["skills"] = split_skills


def _register_error_pages(app):
    for code, title, text in (
        (400, "That request didn't go through", "Your session may have expired. Go back, reload the page and try again."),
        (403, "This area isn't for your account", "Switch to an account with the right role to open this page."),
        (404, "We couldn't find that page", "The listing may have been removed, or the link is mistyped."),
        (413, "That file is too large", "Resumes must be PDFs under 3 MB."),
    ):
        app.register_error_handler(
            code, lambda e, c=code, t=title, x=text: (render_template("error.html", code=c, title=t, text=x), c))
