"""Concrete observers (see events.py for the pattern description)."""
import json
import os
import smtplib
import ssl
import urllib.error
import urllib.request
from datetime import datetime
from email.message import EmailMessage

from ..models.application import AuditModel, NotificationModel
from ..models.application_state import STATES
from ..models.user import UserModel
from .email_design import render
from .events import Observer

EVENTS = [
    "user_registered", "employer_approval_changed", "internship_posted", "internship_status_changed",
    "application_submitted", "application_status_changed", "user_active_changed", "interview_scheduled",
]


class NotificationObserver(Observer):
    """Creates the in-app notifications people see under the bell icon."""

    def update(self, event, p):
        handler = getattr(self, f"_on_{event}", None)
        if handler:
            handler(p)

    def _on_user_registered(self, p):
        if p["role"] == "employer":
            for admin_id in UserModel.admin_ids():
                NotificationModel.add(admin_id, f"{p['name']} registered as an employer and needs approval.",
                                      "/admin/employers")

    def _on_employer_approval_changed(self, p):
        msg = ("Your company was approved. You can now post internships." if p["approved"]
               else "Your company approval was withdrawn. Contact the placement office.")
        NotificationModel.add(p["employer_id"], msg, "/employer")

    def _on_internship_status_changed(self, p):
        if p["actor_role"] == "admin":
            NotificationModel.add(p["employer_id"], f"An admin set “{p['title']}” to {p['status']}.", "/employer")

    def _on_application_submitted(self, p):
        NotificationModel.add(p["employer_id"], f"{p['student_name']} applied for {p['title']}.",
                              f"/employer/applications/{p['application_id']}")
        NotificationModel.add(p["student_id"], f"Your application for {p['title']} was sent.", "/student")

    def _on_application_status_changed(self, p):
        new = STATES[p["new"]].label
        if p["actor_role"] == "employer":
            text = {
                "under_review": f"{p['company']} started reviewing your application for {p['title']}.",
                "shortlisted": f"Good news: you were shortlisted for {p['title']} at {p['company']}.",
                "interview": f"{p['company']} invited you to interview for {p['title']}.",
                "offered": f"{p['company']} made you an offer for {p['title']}.",
                "rejected": f"{p['company']} did not select you for {p['title']}.",
            }.get(p["new"], f"Status of {p['title']} changed to {new}.")
            NotificationModel.add(p["student_id"], text, "/student")
        else:
            verb = {"withdrawn": "withdrew from", "accepted": "accepted the offer for"}.get(p["new"], "updated")
            NotificationModel.add(p["employer_id"], f"{p['student_name']} {verb} {p['title']}.",
                                  f"/employer/applications/{p['application_id']}")

    def _on_interview_scheduled(self, p):
        text = f"An interview for {p['title']} was {p['action']}: {p['starts_display']}."
        NotificationModel.add(p["student_id"], text, f"/student#application-{p['application_id']}")


class AuditLogObserver(Observer):
    """Records every event, giving admins a trail of who did what."""

    def update(self, event, p):
        actor = p.get("actor_id") or p.get("user_id") or p.get("student_id") or p.get("employer_id")
        detail = ", ".join(f"{k}={v}" for k, v in p.items() if k not in ("actor_id",) and not isinstance(v, (dict, list)))
        AuditModel.add(actor, event, detail[:300])


class EmailOutboxObserver(Observer):
    """Deliver event mail through Brevo's web API or SMTP; log the delivery status either way.

    Brevo goes over HTTPS, so it also works on hosts that block SMTP (Railway below the Pro plan).
    """

    BREVO_URL = "https://api.brevo.com/v3/smtp/email"

    def __init__(self, path, enabled=True):
        self.path = path
        self.host = os.environ.get("LADDER_SMTP_HOST", "").strip()
        self.port = int(os.environ.get("LADDER_SMTP_PORT", "587"))
        self.username = os.environ.get("LADDER_SMTP_USERNAME", "").strip()
        self.password = os.environ.get("LADDER_SMTP_PASSWORD", "")
        self.api_key = os.environ.get("LADDER_BREVO_API_KEY", "").strip()
        self.sender = (os.environ.get("LADDER_MAIL_FROM")
                       or os.environ.get("LADDER_SMTP_FROM", self.username)).strip()
        self.use_tls = os.environ.get("LADDER_SMTP_USE_TLS", "true").lower() in ("1", "true", "yes", "on")
        self.use_ssl = os.environ.get("LADDER_SMTP_USE_SSL", "false").lower() in ("1", "true", "yes", "on")
        self.timeout = 12
        domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
        self.site_url = (os.environ.get("LADDER_PUBLIC_URL", "").strip()
                         or (f"https://{domain}" if domain else ""))
        self.enabled = bool(enabled and self.sender and (self.api_key or self.host))

    def update(self, event, p):
        try:
            messages = self._messages(event, p)
        except Exception as exc:
            self._log(f"FAILED ({type(exc).__name__}: {exc})", event, "", "Could not build e-mail")
            return
        for recipient, subject, body in messages:
            try:
                if not self.enabled:
                    self._log("NOT SENT (SMTP not configured)", event, recipient, subject)
                    continue
                if self.api_key and recipient.endswith(".test"):
                    # The sample accounts have made-up addresses; bounces would hurt the sender.
                    self._log("NOT SENT (demo address)", event, recipient, subject)
                    continue
                self._send(recipient, subject, body, self._html(event, recipient, subject, body))
                self._log("SENT", event, recipient, subject)
            except Exception as exc:
                # A mail provider outage must not roll back the user's portal action.
                self._log(f"FAILED ({type(exc).__name__}: {exc})", event, recipient, subject)

    def _messages(self, event, p):
        if event == "application_submitted":
            return [
                (self._email(p.get("employer_id")), f"New application: {p['title']}",
                 f"{p['student_name']} applied for {p['title']}. Sign in to review the application."),
                (self._email(p.get("student_id")), f"Application received: {p['title']}",
                 f"Your application for {p['title']} was submitted successfully."),
            ]
        if event == "application_status_changed":
            if p.get("actor_role") == "employer":
                state = STATES[p["new"]].label
                body = f"Your application for {p['title']} at {p['company']} is now: {state}."
                if p.get("note"):
                    body += f"\n\nMessage from the employer: {p['note']}"
                return [(self._email(p.get("student_id")), f"Application update: {p['title']}", body)]
            action = {"withdrawn": "withdrew from", "accepted": "accepted the offer for"}.get(p.get("new"), "updated")
            return [(self._email(p.get("employer_id")), f"Applicant update: {p['title']}",
                     f"{p['student_name']} {action} {p['title']}.")]
        if event == "employer_approval_changed":
            status = "approved" if p["approved"] else "not approved"
            return [(self._email(p.get("employer_id")), f"Company approval {status}",
                     f"Your company was {status}. Sign in to the Ladder portal for details.")]
        if event == "internship_posted":
            return [(self._email(p.get("actor_id")), f"Internship posted: {p['title']}",
                     f"Your internship listing, {p['title']}, was published.")]
        if event == "internship_status_changed" and p.get("actor_role") == "admin":
            return [(self._email(p.get("employer_id")), f"Listing update: {p['title']}",
                     f"An administrator changed your listing {p['title']} to {p['status']}.")]
        if event == "user_active_changed":
            status = "active" if p["active"] else "deactivated"
            return [(self._email(p.get("user_id")), f"Ladder account {status}",
                     f"Your Ladder account has been {status} by an administrator.")]
        if event == "interview_scheduled":
            action = "updated" if p.get("action") == "updated" else "scheduled"
            body = (f"An interview for {p['title']} was {action}.\n"
                    f"When: {p['starts_display']} to {p['ends_display']} ({p['timezone_label']})\n"
                    f"Location or meeting link: {p['location'] or 'Not specified'}")
            if p.get("notes"):
                body += f"\n\nNotes: {p['notes']}"
            body += "\n\nSign in to Ladder to download the calendar invitation."
            return [(self._email(p.get("student_id")), f"Interview {action}: {p['title']}", body)]
        return []

    @staticmethod
    def _email(user_id):
        user = UserModel.get(user_id) if user_id else None
        return user.get("email", "") if user else ""

    def _html(self, event, recipient, subject, body):
        user = UserModel.by_email(recipient) if recipient else None
        return render(event, subject, body, (user or {}).get("name") or "", self.site_url)

    def _send(self, recipient, subject, body, html=None):
        if not recipient:
            raise ValueError("No recipient email address was found")
        if self.api_key:
            self._send_brevo(recipient, subject, body, html)
            return
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)
        if html:
            message.add_alternative(html, subtype="html")
        context = ssl.create_default_context()
        if self.use_ssl:
            with smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout, context=context) as server:
                if self.username:
                    server.login(self.username, self.password)
                server.send_message(message)
        else:
            with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as server:
                server.ehlo()
                if self.use_tls:
                    server.starttls(context=context)
                    server.ehlo()
                if self.username:
                    server.login(self.username, self.password)
                server.send_message(message)

    def _send_brevo(self, recipient, subject, body, html=None):
        payload = {"sender": {"name": "Ladder", "email": self.sender}, "to": [{"email": recipient}],
                   "subject": subject, "textContent": body}
        if html:
            payload["htmlContent"] = html
        request = urllib.request.Request(
            self.BREVO_URL, data=json.dumps(payload).encode("utf-8"), method="POST",
            headers={"api-key": self.api_key, "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout):
                pass
        except urllib.error.HTTPError as exc:
            # Brevo explains the reason (bad key, unverified sender...) in the response body.
            reason = exc.read().decode("utf-8", "replace")[:200]
            raise OSError(f"Brevo refused the e-mail: {exc.code} {reason}") from exc

    def _log(self, status, event, recipient, subject):
        if self.enabled and "demo address" not in status:  # shows up in the hosting provider's log viewer
            print(f"E-mail {status}: {event} to={recipient or '(missing)'}", flush=True)
        try:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {status}: {event} to={recipient or '(missing)'} "
                         f"subject={subject!r}\n")
        except OSError as exc:
            print(f"E-mail delivery log unavailable ({exc}); {status}: {event} to {recipient or '(missing)'}")


def register_observers(bus, outbox_path, enable_email=True):
    notif, audit = NotificationObserver(), AuditLogObserver()
    mail = EmailOutboxObserver(outbox_path, enabled=enable_email)
    for ev in EVENTS:
        bus.subscribe(ev, notif)
    bus.subscribe("*", audit)
    if enable_email:
        for ev in EVENTS:
            bus.subscribe(ev, mail)
        if mail.enabled:
            print(f"E-mail is ON ({'Brevo' if mail.api_key else 'SMTP'})", flush=True)
        else:
            print("E-mail is OFF: set LADDER_BREVO_API_KEY and LADDER_MAIL_FROM", flush=True)
    os.makedirs(os.path.dirname(outbox_path), exist_ok=True)
    return mail
