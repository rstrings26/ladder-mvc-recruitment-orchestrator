"""End-to-end and pattern tests.   Run:  python -m unittest discover -s tests -v"""
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ladder import create_app                                     # noqa: E402
from ladder.models.application_state import (                   # noqa: E402
    IllegalTransition, Offered, Submitted, state_for)
from ladder.models.database import Database                      # noqa: E402
from ladder.models.interview import InterviewModel, parse_local_datetime  # noqa: E402
from ladder.models.user import Admin, Employer, Student, UserFactory  # noqa: E402
from ladder.seed import DEMO_PASSWORD, seed                      # noqa: E402
from ladder.services.events import EventBus, Observer            # noqa: E402
from ladder.services.observers import EmailOutboxObserver         # noqa: E402

os.environ.pop("LADDER_BREVO_API_KEY", None)  # tests must never send real mail

FUTURE = (date.today() + timedelta(days=20)).isoformat()
LETTER = "I enjoy building real software and would love to learn from your team this semester."


STUDENT = {"name": "New Student", "email": "new@s.test", "password": "secret1", "city": "Lahore",
           "university": "BU", "degree": "BSCS", "semester": "5", "skills": "Python"}
COMPANY = {"name": "Boss", "email": "boss@co.test", "password": "secret1", "company": "New Co",
           "industry": "Software", "city": "Lahore", "about": "We build apps."}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(db_path=os.path.join(self.tmp.name, "t.db"), testing=True)
        self.facade = self.app.extensions["facade"]
        seed(self.facade)

    def tearDown(self):
        Database.instance().close()
        self.tmp.cleanup()

    def client(self, email=None, password=DEMO_PASSWORD):
        c = self.app.test_client()
        if email:
            r = self.post(c, "/login", {"email": email, "password": password})
            self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:300])
        return c

    @staticmethod
    def uid(email):
        return Database.instance().one("SELECT id FROM users WHERE email=?", (email,))["id"]

    @staticmethod
    def post(c, url, data=None, **kw):
        with c.session_transaction() as s:
            s.setdefault("_csrf", "tok")
            token = s["_csrf"]
        return c.post(url, data={**(data or {}), "_csrf": token}, **kw)


class PatternTests(Base):
    def test_singleton_returns_one_instance(self):
        self.assertIs(Database.instance(), Database.instance())

    def test_factory_builds_right_class(self):
        self.assertIsInstance(UserFactory.create("student", email="a@b.co", name="A", password="secret1"), Student)
        self.assertIsInstance(UserFactory.create("employer", email="a@b.co", name="A", password="secret1"), Employer)
        self.assertIsInstance(UserFactory.create("admin", email="a@b.co", name="A", password="secret1"), Admin)
        with self.assertRaises(ValueError):
            UserFactory.create("ghost", email="a@b.co", name="A", password="x")

    def test_state_transitions(self):
        s = Submitted()
        self.assertEqual(s.transition("under_review", "employer").name, "under_review")
        with self.assertRaises(IllegalTransition):
            s.transition("offered", "employer")           # cannot skip stages
        with self.assertRaises(IllegalTransition):
            s.transition("under_review", "student")       # students cannot review themselves
        self.assertEqual(Offered().transition("accepted", "student").name, "accepted")
        with self.assertRaises(IllegalTransition):
            state_for("accepted").transition("rejected", "employer")   # terminal
        labels = [l for _, l in Offered().actions_for("student")]
        self.assertIn("Decline offer", labels)

    def test_observer_receives_events(self):
        seen = []

        class Spy(Observer):
            def update(self, event, payload):
                seen.append(event)

        bus = EventBus()
        exact, wildcard = Spy(), Spy()
        bus.subscribe("a", exact)
        bus.subscribe("*", wildcard)
        bus.publish("a", x=1)
        bus.publish("b")
        self.assertEqual(seen, ["a", "a", "b"])
        bus.unsubscribe("a", exact)
        bus.publish("a")
        self.assertEqual(seen, ["a", "a", "b", "a"])


class EmailObserverTests(Base):
    def test_application_submission_sends_to_student_and_employer(self):
        settings = {
            "LADDER_SMTP_HOST": "smtp.example.test",
            "LADDER_SMTP_PORT": "587",
            "LADDER_SMTP_USERNAME": "sender@example.test",
            "LADDER_SMTP_PASSWORD": "test-password",
            "LADDER_SMTP_FROM": "sender@example.test",
            "LADDER_SMTP_USE_TLS": "true",
            "LADDER_SMTP_USE_SSL": "false",
        }
        with patch.dict(os.environ, settings):
            observer = EmailOutboxObserver(os.path.join(self.tmp.name, "outbox.log"))
        payload = {
            "student_id": self.uid("ali@student.test"),
            "employer_id": self.uid("hr@northwind.test"),
            "student_name": "Ali Raza",
            "title": "Backend Intern",
        }
        with patch.object(observer, "_send") as send:
            observer.update("application_submitted", payload)
        self.assertEqual(send.call_count, 2)
        self.assertEqual({call.args[0] for call in send.call_args_list},
                         {"ali@student.test", "hr@northwind.test"})

    def test_smtp_uses_starttls_and_authentication(self):
        settings = {
            "LADDER_SMTP_HOST": "smtp.example.test",
            "LADDER_SMTP_PORT": "587",
            "LADDER_SMTP_USERNAME": "sender@example.test",
            "LADDER_SMTP_PASSWORD": "test-password",
            "LADDER_SMTP_FROM": "sender@example.test",
            "LADDER_SMTP_USE_TLS": "true",
            "LADDER_SMTP_USE_SSL": "false",
        }
        with patch.dict(os.environ, settings):
            observer = EmailOutboxObserver(os.path.join(self.tmp.name, "outbox.log"))
        with patch("ladder.services.observers.smtplib.SMTP") as smtp:
            server = smtp.return_value.__enter__.return_value
            observer._send("student@example.test", "Subject", "Body")
        smtp.assert_called_once_with("smtp.example.test", 587, timeout=12)
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("sender@example.test", "test-password")
        message = server.send_message.call_args.args[0]
        self.assertEqual(message["To"], "student@example.test")

    def test_smtp_implicit_ssl_path(self):
        settings = {
            "LADDER_SMTP_HOST": "smtp.example.test", "LADDER_SMTP_PORT": "465",
            "LADDER_SMTP_FROM": "sender@example.test", "LADDER_SMTP_USE_TLS": "false",
            "LADDER_SMTP_USE_SSL": "true",
        }
        with patch.dict(os.environ, settings):
            observer = EmailOutboxObserver(os.path.join(self.tmp.name, "outbox.log"))
        with patch("ladder.services.observers.smtplib.SMTP_SSL") as smtp_ssl:
            server = smtp_ssl.return_value.__enter__.return_value
            observer._send("student@example.test", "Subject", "Body")
        smtp_ssl.assert_called_once()
        server.send_message.assert_called_once()

    def test_brevo_sends_over_https_and_skips_demo_addresses(self):
        log_path = os.path.join(self.tmp.name, "outbox.log")
        settings = {"LADDER_BREVO_API_KEY": "test-key", "LADDER_MAIL_FROM": "sender@example.com"}
        with patch.dict(os.environ, settings):
            observer = EmailOutboxObserver(log_path)
        with patch("ladder.services.observers.urllib.request.urlopen") as urlopen:
            observer.update("user_active_changed", {"user_id": self.uid("ali@student.test"), "active": True})
            urlopen.assert_not_called()
            observer._send("real.person@example.com", "Hello", "Body")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(request.get_header("Api-key"), "test-key")
        payload = json.loads(request.data)
        self.assertEqual(payload["sender"]["email"], "sender@example.com")
        self.assertEqual(payload["to"], [{"email": "real.person@example.com"}])
        with open(log_path, encoding="utf-8") as log:
            self.assertIn("NOT SENT (demo address)", log.read())

    def test_email_has_a_designed_html_version_with_user_text_escaped(self):
        settings = {"LADDER_SMTP_HOST": "smtp.example.test", "LADDER_SMTP_FROM": "sender@example.test",
                    "LADDER_PUBLIC_URL": "https://ladder.example.test"}
        with patch.dict(os.environ, settings):
            observer = EmailOutboxObserver(os.path.join(self.tmp.name, "outbox.log"))
        with patch("ladder.services.observers.smtplib.SMTP") as smtp:
            server = smtp.return_value.__enter__.return_value
            observer.update("application_status_changed", {
                "actor_role": "employer", "student_id": self.uid("ali@student.test"), "new": "shortlisted",
                "title": "Data Intern", "company": "Northwind", "note": "<script>alert(1)</script>"})
        message = server.send_message.call_args.args[0]
        plain = message.get_body(("plain",)).get_content()
        html = message.get_body(("html",)).get_content()
        self.assertIn("Data Intern", plain)
        self.assertIn("Data Intern", html)
        self.assertIn("Hi Ali,", html)
        self.assertIn('href="https://ladder.example.test"', html)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_unconfigured_smtp_records_not_sent(self):
        log_path = os.path.join(self.tmp.name, "outbox.log")
        observer = EmailOutboxObserver(log_path, enabled=False)
        payload = {"student_id": self.uid("ali@student.test"), "employer_id": self.uid("hr@northwind.test"),
                   "student_name": "Ali Raza", "title": "Backend Intern"}
        observer.update("application_submitted", payload)
        with open(log_path, encoding="utf-8") as log:
            self.assertEqual(log.read().count("NOT SENT (SMTP not configured)"), 2)

    def test_email_templates_cover_events_and_recipients(self):
        observer = EmailOutboxObserver(os.path.join(self.tmp.name, "outbox.log"), enabled=False)
        student_id = self.uid("ali@student.test")
        employer_id = self.uid("hr@northwind.test")
        base = {"student_id": student_id, "employer_id": employer_id,
                "student_name": "Ali Raza", "title": "Backend Intern", "company": "Northwind Labs"}
        cases = [
            ("application_status_changed", {**base, "actor_role": "employer", "new": "shortlisted", "note": "Great"}, "ali@student.test"),
            ("application_status_changed", {**base, "actor_role": "student", "new": "withdrawn"}, "hr@northwind.test"),
            ("employer_approval_changed", {"employer_id": employer_id, "approved": True}, "hr@northwind.test"),
            ("internship_posted", {"actor_id": employer_id, "title": "Backend Intern"}, "hr@northwind.test"),
            ("internship_status_changed", {"actor_role": "admin", "employer_id": employer_id,
                                             "title": "Backend Intern", "status": "closed"}, "hr@northwind.test"),
            ("user_active_changed", {"user_id": student_id, "active": False}, "ali@student.test"),
            ("interview_scheduled", {**base, "action": "scheduled", "starts_display": "Monday",
                                      "ends_display": "Monday", "timezone_label": "UTC",
                                      "location": "Online", "notes": "Prepare"}, "ali@student.test"),
        ]
        for event, payload, expected_recipient in cases:
            with self.subTest(event=event, actor=payload.get("actor_role")):
                messages = observer._messages(event, payload)
                self.assertEqual(len(messages), 1)
                self.assertEqual(messages[0][0], expected_recipient)
                self.assertTrue(messages[0][1])
                self.assertTrue(messages[0][2])
        self.assertEqual(observer._messages("unknown_event", {}), [])

    def test_smtp_failure_is_logged_without_raising(self):
        settings = {"LADDER_SMTP_HOST": "smtp.example.test", "LADDER_SMTP_FROM": "sender@example.test"}
        log_path = os.path.join(self.tmp.name, "outbox.log")
        with patch.dict(os.environ, settings):
            observer = EmailOutboxObserver(log_path)
        payload = {"student_id": self.uid("ali@student.test"), "employer_id": self.uid("hr@northwind.test"),
                   "student_name": "Ali Raza", "title": "Backend Intern"}
        with patch.object(observer, "_send", side_effect=OSError("SMTP unavailable")):
            observer.update("application_submitted", payload)
        with open(log_path, encoding="utf-8") as log:
            self.assertEqual(log.read().count("FAILED (OSError"), 2)


class AuthTests(Base):
    def test_register_asks_who_you_are(self):
        page = self.app.test_client().get("/register").get_data(as_text=True)
        self.assertIn("I'm a student", page)
        self.assertIn("I'm an employer", page)

    def test_student_sign_up_with_resume_celebrates_once(self):
        c = self.app.test_client()
        data = {**STUDENT, "linkedin": "javascript:alert(1)",
                "resume": (io.BytesIO(b"%PDF-1.4 x"), "cv.pdf")}
        r = self.post(c, "/register?role=student", data, content_type="multipart/form-data")
        self.assertEqual(r.headers["Location"], "/")
        self.assertIn("Browse your ideal jobs", c.get("/").get_data(as_text=True))
        self.assertNotIn("Browse your ideal jobs", c.get("/").get_data(as_text=True))
        row = Database.instance().one("SELECT * FROM student_profiles WHERE user_id=?", (self.uid("new@s.test"),))
        self.assertEqual((row["city"], row["semester"], row["linkedin"]), ("Lahore", 5, "https://javascript:alert(1)"))
        self.assertTrue(row["resume_file"].endswith(".pdf"))

    def test_bad_sign_up_creates_no_account(self):
        c = self.app.test_client()
        for bad, message in (({"skills": " , "}, "at least one skill"), ({"city": ""}, "Fill in: City"),
                             ({"semester": "40"}, "between 1 and 12")):
            r = self.post(c, "/register?role=student", {**STUDENT, **bad})
            self.assertIn(message, r.get_data(as_text=True))
        r = self.post(c, "/register?role=student", {**STUDENT, "resume": (io.BytesIO(b"x"), "cv.txt")},
                      content_type="multipart/form-data")
        self.assertIn('data-start="5"', r.get_data(as_text=True))
        r = self.post(c, "/register?role=student", STUDENT)
        self.assertIn("It is required", r.get_data(as_text=True))
        self.assertIsNone(Database.instance().one("SELECT 1 FROM users WHERE email='new@s.test'"))

    def test_company_sign_up_celebrates_once(self):
        c = self.app.test_client()
        r = self.post(c, "/register?role=employer", COMPANY)
        self.assertEqual(r.headers["Location"], "/employer")
        self.assertIn("Find your ideal interns", c.get("/employer").get_data(as_text=True))
        self.assertNotIn("Find your ideal interns", c.get("/employer").get_data(as_text=True))

    def test_duplicate_and_weak_passwords_rejected(self):
        c = self.app.test_client()
        r = self.post(c, "/register?role=student", {"name": "X", "email": "ali@student.test", "password": "secret1"})
        self.assertIn("already exists", r.get_data(as_text=True))
        r = self.post(c, "/register?role=student", {"name": "X", "email": "x@y.test", "password": "123"})
        self.assertIn("at least 6", r.get_data(as_text=True))

    def test_bad_login(self):
        c = self.app.test_client()
        self.assertEqual(c.get("/login").status_code, 200)
        r = self.post(c, "/login", {"email": "ali@student.test", "password": "wrong"})
        self.assertIn("incorrect", r.get_data(as_text=True))

    def test_csrf_enforced(self):
        c = self.app.test_client()
        self.assertEqual(c.post("/login", data={"email": "a", "password": "b"}).status_code, 400)

    def test_role_protection(self):
        s = self.client("ali@student.test")
        self.assertEqual(s.get("/employer").status_code, 403)
        self.assertEqual(s.get("/admin").status_code, 403)
        self.assertEqual(self.app.test_client().get("/student").status_code, 302)



class StudentFlowTests(Base):
    def test_search_filters(self):
        c = self.app.test_client()
        html = c.get("/?q=Flutter").get_data(as_text=True)
        self.assertIn("Mobile App Intern", html)
        self.assertNotIn("Data Science Intern", html)
        html = c.get("/?category=Finance").get_data(as_text=True)
        self.assertIn("Risk &amp; Fraud", html)
        self.assertIn("No internships match", c.get("/?q=zzzzzz").get_data(as_text=True))
        # Pixel Mill is unapproved: it never appears
        self.assertNotIn("Pixel Mill", c.get("/").get_data(as_text=True))

    def test_apply_duplicate_and_withdraw(self):
        c = self.client("zara@student.test")
        r = self.post(c, "/student/apply/2", {"cover_letter": LETTER}, follow_redirects=True)   # QA intern
        self.assertIn("Application sent", r.get_data(as_text=True))
        r = self.post(c, "/student/apply/2", {"cover_letter": LETTER}, follow_redirects=True)
        self.assertIn("already applied", r.get_data(as_text=True))
        r = self.post(c, "/student/apply/3", {"cover_letter": "short"}, follow_redirects=True)
        self.assertIn("at least 40", r.get_data(as_text=True))
        aid = Database.instance().one("SELECT id FROM applications WHERE internship_id=2 AND student_id=?", (self.uid("zara@student.test"),))["id"]
        r = self.post(c, f"/student/applications/{aid}/withdrawn", follow_redirects=True)
        self.assertIn("Withdrawn", r.get_data(as_text=True))

    def test_cannot_apply_without_resume_and_employer_sees_it(self):
        student = self.client("zara@student.test")
        zara = self.uid("zara@student.test")
        name = Database.instance().one("SELECT resume_file FROM student_profiles WHERE user_id=?", (zara,))["resume_file"]
        Database.instance().execute("UPDATE student_profiles SET resume_file=NULL WHERE user_id=?", (zara,))
        r = self.post(student, "/student/apply/2", {"cover_letter": LETTER}, follow_redirects=True)
        self.assertIn("Upload your resume", r.get_data(as_text=True))
        Database.instance().execute("UPDATE student_profiles SET resume_file=? WHERE user_id=?", (name, zara))
        self.post(student, "/student/apply/2", {"cover_letter": LETTER})
        employer = self.client("hr@northwind.test")
        self.assertIn("View PDF", employer.get("/employer/internships/2/applicants").get_data(as_text=True))
        resume = employer.get(f"/resume/{zara}")
        self.assertTrue(resume.data.startswith(b"%PDF"))
        resume.close()

    def test_student_cannot_touch_others_application(self):
        c = self.client("ali@student.test")
        aid = Database.instance().one("SELECT id FROM applications WHERE student_id=?", (self.uid("zara@student.test"),))["id"]
        r = self.post(c, f"/student/applications/{aid}/withdrawn", follow_redirects=True)
        self.assertIn("not your application", r.get_data(as_text=True))

    def test_accept_offer_and_auto_close(self):
        c = self.client("maryam@student.test")      # has an offer for Flutter intern (2 openings)
        aid = Database.instance().one("SELECT id FROM applications WHERE status='offered'")["id"]
        r = self.post(c, f"/student/applications/{aid}/accepted", follow_redirects=True)
        self.assertIn("Accepted", r.get_data(as_text=True))
        # employer was notified through the Observer
        n = Database.instance().one("SELECT COUNT(*) c FROM notifications WHERE message LIKE '%accepted the offer%'")["c"]
        self.assertEqual(n, 1)

    def test_save_and_profile_and_resume(self):
        c = self.client("ali@student.test")
        self.post(c, "/student/save/1")
        self.assertIn("Backend Developer", c.get("/student/saved").get_data(as_text=True))
        data = {"name": "Ali R", "university": "BU", "degree": "BSCS", "semester": "6", "gpa": "3.5",
                "skills": "Python, python, SQL", "bio": "hi", "phone": "0300",
                "resume": (io.BytesIO(b"%PDF-1.4 fake"), "cv.pdf")}
        r = self.post(c, "/student/profile", data, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn("Profile saved", r.get_data(as_text=True))
        profile = c.get("/student/profile").get_data(as_text=True)
        self.assertIn("Resume preview", profile)
        self.assertIn("application/pdf", profile)
        ali = self.uid("ali@student.test")
        own_resume = c.get(f"/resume/{ali}")
        self.assertEqual(own_resume.status_code, 200)
        own_resume.close()
        # a student cannot read another student's resume
        self.assertEqual(self.client("maryam@student.test").get(f"/resume/{ali}").status_code, 404)
        # the employer he applied to can; an unrelated employer cannot
        employer_resume = self.client("hr@northwind.test").get(f"/resume/{ali}")
        self.assertEqual(employer_resume.status_code, 200)
        employer_resume.close()
        employer_application = self.client("hr@northwind.test").get("/employer/applications/1").get_data(as_text=True)
        self.assertIn("Open PDF in new tab", employer_application)
        self.assertEqual(self.client("talent@brightpay.test").get(f"/resume/{ali}").status_code, 404)


class EmployerFlowTests(Base):
    FORM = {"title": "Data Engineer Intern", "category": "Data & AI", "mode": "remote", "location": "Lahore",
            "description": "Build ETL pipelines for analytics dashboards with our data team.", "skills": "SQL, Python",
            "stipend": "40000", "duration_weeks": "8", "openings": "1", "deadline": FUTURE}

    def test_post_edit_close_delete(self):
        c = self.client("hr@northwind.test")
        self.assertEqual(c.get("/employer/internships/new").status_code, 200)
        r = self.post(c, "/employer/internships/new", self.FORM, follow_redirects=True)
        self.assertIn("Internship published", r.get_data(as_text=True))
        iid = Database.instance().one("SELECT id FROM internships WHERE title='Data Engineer Intern'")["id"]
        self.assertIn("Data Engineer Intern", self.app.test_client().get("/").get_data(as_text=True))
        self.post(c, f"/employer/internships/{iid}/edit", {**self.FORM, "title": "Data Engineer Intern II"})
        self.assertIn("Data Engineer Intern II", c.get("/employer").get_data(as_text=True))
        self.post(c, f"/employer/internships/{iid}/status/closed")
        self.assertNotIn("Data Engineer Intern II", self.app.test_client().get("/").get_data(as_text=True))
        r = self.post(c, f"/employer/internships/{iid}/delete", follow_redirects=True)
        self.assertIn("deleted", r.get_data(as_text=True))

    def test_validation(self):
        c = self.client("hr@northwind.test")
        r = self.post(c, "/employer/internships/new", {**self.FORM, "title": "x"})
        self.assertIn("at least 5", r.get_data(as_text=True))
        r = self.post(c, "/employer/internships/new", {**self.FORM, "deadline": "2020-01-01"})
        self.assertIn("past", r.get_data(as_text=True))

    def test_unapproved_employer_cannot_post(self):
        c = self.client("jobs@pixelmill.test")
        r = self.post(c, "/employer/internships/new", self.FORM)
        self.assertIn("must be approved", r.get_data(as_text=True))

    def test_cannot_delete_with_applicants(self):
        c = self.client("hr@northwind.test")
        r = self.post(c, "/employer/internships/1/delete", follow_redirects=True)
        self.assertIn("only be closed", r.get_data(as_text=True))

    def test_review_pipeline_full_run(self):
        e = self.client("talent@brightpay.test")
        s = self.client("zara@student.test")
        self.post(s, "/student/apply/4", {"cover_letter": LETTER})
        aid = Database.instance().one("SELECT id FROM applications WHERE internship_id=4")["id"]
        for target in ("under_review", "shortlisted", "interview", "offered"):
            r = self.post(e, f"/employer/applications/{aid}/{target}", {"note": "ok"}, follow_redirects=True)
            self.assertEqual(r.status_code, 200)
        self.assertEqual(Database.instance().one("SELECT status FROM applications WHERE id=?", (aid,))["status"], "offered")
        r = self.post(e, f"/employer/applications/{aid}/shortlisted", follow_redirects=True)   # illegal
        self.assertIn("cannot move", r.get_data(as_text=True))
        self.post(s, f"/student/applications/{aid}/accepted")
        self.assertEqual(Database.instance().one("SELECT status FROM applications WHERE id=?", (aid,))["status"], "accepted")
        hist = Database.instance().one("SELECT COUNT(*) c FROM application_history WHERE application_id=?", (aid,))["c"]
        self.assertEqual(hist, 6)

    def test_schedule_interview_notifies_student_and_downloads_calendar(self):
        employer = self.client("talent@brightpay.test")
        student = self.client("zara@student.test")
        self.post(student, "/student/apply/4", {"cover_letter": LETTER})
        aid = Database.instance().one(
            "SELECT id FROM applications WHERE internship_id=4 AND student_id=?",
            (self.uid("zara@student.test"),))["id"]
        for target in ("under_review", "shortlisted"):
            self.post(employer, f"/employer/applications/{aid}/{target}")

        start = (datetime.now() + timedelta(days=3)).replace(hour=14, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)
        response = self.post(employer, f"/employer/applications/{aid}/schedule-interview", {
            "starts_at": start.strftime("%Y-%m-%dT%H:%M"),
            "ends_at": end.strftime("%Y-%m-%dT%H:%M"),
            "timezone": "Asia/Karachi", "location": "Video call", "notes": "Bring portfolio",
        }, follow_redirects=True)
        self.assertIn("Interview scheduled", response.get_data(as_text=True))
        interview = InterviewModel.for_application(aid)
        self.assertIsNotNone(interview)
        self.assertIn("interview", Database.instance().one(
            "SELECT message FROM notifications WHERE user_id=? AND message LIKE '%interview%'",
            (self.uid("zara@student.test"),))["message"].lower())
        self.assertIn("Add to calendar", student.get("/student").get_data(as_text=True))
        calendar = student.get(f"/interviews/{interview['id']}/calendar.ics")
        self.assertEqual(calendar.status_code, 200)
        self.assertIn("BEGIN:VCALENDAR", calendar.get_data(as_text=True))
        self.assertEqual(self.client("maryam@student.test").get(
            f"/interviews/{interview['id']}/calendar.ics").status_code, 404)

    def test_invalid_interview_local_times_are_rejected(self):
        with self.assertRaises(ValueError):
            parse_local_datetime("2027-04-01T10:00", "Mars/Olympus")
        with self.assertRaises(ValueError):
            parse_local_datetime("not-a-date", "Asia/Karachi")

    def test_other_employer_blocked(self):
        c = self.client("jobs@pixelmill.test")
        self.assertEqual(c.get("/employer/applications/1").status_code, 404)
        r = self.post(c, "/employer/applications/1/under_review", follow_redirects=True)
        self.assertIn("another employer", r.get_data(as_text=True))


class AdminFlowTests(Base):
    def test_approval_unlocks_posting(self):
        a = self.client("admin@ladder.test", "admin123")
        pm = Database.instance().one("SELECT id FROM users WHERE email='jobs@pixelmill.test'")["id"]
        self.assertIn("Pixel Mill", a.get("/admin").get_data(as_text=True))
        self.post(a, f"/admin/employers/{pm}/approve")
        c = self.client("jobs@pixelmill.test")
        r = self.post(c, "/employer/internships/new", EmployerFlowTests.FORM, follow_redirects=True)
        self.assertIn("Internship published", r.get_data(as_text=True))

    def test_remove_listing_and_deactivate_user(self):
        a = self.client("admin@ladder.test", "admin123")
        self.post(a, "/admin/internships/1/removed")
        self.assertNotIn("Backend Developer Intern", self.app.test_client().get("/").get_data(as_text=True))
        self.assertEqual(self.app.test_client().get("/internships/1").status_code, 404)
        uid = Database.instance().one("SELECT id FROM users WHERE email='ali@student.test'")["id"]
        self.post(a, f"/admin/users/{uid}/deactivate")
        r = self.post(self.app.test_client(), "/login", {"email": "ali@student.test", "password": DEMO_PASSWORD})
        self.assertIn("deactivated", r.get_data(as_text=True))
        for page in ("/admin", "/admin/employers", "/admin/internships", "/admin/users", "/admin/audit"):
            self.assertEqual(a.get(page).status_code, 200, page)
        self.assertIn("application_status_changed", a.get("/admin/audit").get_data(as_text=True))

    def test_notifications_flow(self):
        c = self.client("zara@student.test")
        html = c.get("/notifications").get_data(as_text=True)
        self.assertIn("shortlisted", html)
        self.post(c, "/notifications/read")
        self.assertEqual(Database.instance().one(
            "SELECT COUNT(*) c FROM notifications WHERE user_id=? AND is_read=0", (self.uid("zara@student.test"),))["c"], 0)


class RemainingWorkflowTests(Base):
    def test_employer_registration_company_edit_and_logout(self):
        c = self.app.test_client()
        response = self.post(c, "/register?role=employer", {
            "name": "New Employer", "company": "Example Studio", "email": "new-employer@example.test",
            "password": "securepass123", "industry": "Software", "city": "Lahore", "about": "A studio.",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/employer"))
        uid = self.uid("new-employer@example.test")
        self.assertEqual(c.get("/employer/company").status_code, 200)
        response = self.post(c, "/employer/company", {
            "name": "New Employer", "company": "Example Studio Updated", "industry": "Data",
            "city": "Karachi", "website": "https://example.test", "about": "A sample company.",
        }, follow_redirects=True)
        self.assertIn("Company profile saved", response.get_data(as_text=True))
        self.assertEqual(Database.instance().one(
            "SELECT company FROM employer_profiles WHERE user_id=?", (uid,))["company"], "Example Studio Updated")
        self.post(c, "/logout")
        self.assertEqual(c.get("/employer").status_code, 302)

    def test_public_detail_save_toggle_and_notification_open(self):
        c = self.client("ali@student.test")
        self.assertEqual(c.get("/internships/1").status_code, 200)
        self.post(c, "/student/save/1")
        self.assertIsNotNone(Database.instance().one(
            "SELECT 1 FROM saved_internships WHERE student_id=? AND internship_id=1", (self.uid("ali@student.test"),)))
        self.post(c, "/student/save/1")
        self.assertIsNone(Database.instance().one(
            "SELECT 1 FROM saved_internships WHERE student_id=? AND internship_id=1", (self.uid("ali@student.test"),)))
        notification = Database.instance().one(
            "SELECT id,link FROM notifications WHERE user_id=? ORDER BY id LIMIT 1", (self.uid("ali@student.test"),))
        response = c.get(f"/notifications/{notification['id']}/open")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], notification["link"])
        self.assertEqual(Database.instance().one(
            "SELECT is_read FROM notifications WHERE id=?", (notification["id"],))["is_read"], 1)

    def test_employer_company_applicant_pages_and_reopen_button(self):
        c = self.client("hr@northwind.test")
        self.assertEqual(c.get("/employer/company").status_code, 200)
        self.assertEqual(c.get("/employer/internships/1/applicants").status_code, 200)
        self.assertEqual(c.get("/employer/applications/1").status_code, 200)
        self.post(c, "/employer/internships/1/status/closed")
        self.post(c, "/employer/internships/1/status/open")
        self.assertEqual(Database.instance().one(
            "SELECT status FROM internships WHERE id=1")["status"], "open")

    def test_admin_activate_button_and_filtered_lists(self):
        c = self.client("admin@ladder.test", "admin123")
        uid = self.uid("zara@student.test")
        self.post(c, f"/admin/users/{uid}/deactivate")
        self.post(c, f"/admin/users/{uid}/activate")
        self.assertEqual(Database.instance().one(
            "SELECT is_active FROM users WHERE id=?", (uid,))["is_active"], 1)
        self.assertEqual(c.get("/admin/employers?q=Northwind").status_code, 200)
        self.assertEqual(c.get("/admin/internships?q=Backend").status_code, 200)
        self.assertEqual(c.get("/admin/users?role=student&q=Zara").status_code, 200)


if __name__ == "__main__":
    unittest.main()
