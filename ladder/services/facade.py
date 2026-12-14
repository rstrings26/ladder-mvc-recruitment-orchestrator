"""Portal facade.

DESIGN PATTERN (Structural): FACADE
-----------------------------------
Posting an internship, applying, or moving an application along involves
several subsystems: validation, models, the State objects and the event bus.
``PortalFacade`` gives the controllers one small, task-shaped interface
(``apply``, ``change_application_status`` ...).  Controllers never touch the
models directly for writes, which keeps them thin and keeps all business
rules in one place.
"""
import os
import re
import uuid
from datetime import date, datetime

from ..models.application import ApplicationModel, AuditModel, NotificationModel
from ..models.application_state import IllegalTransition, STATES, state_for
from ..models.internship import CATEGORIES, MODES, InternshipModel, match_score
from ..models.profile_fields import EMPLOYER_FIELDS, STUDENT_FIELDS
from ..models.user import UserFactory, UserModel

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class PortalError(Exception):
    """A rule was broken; the message is safe to show to the user."""

    def __init__(self, message, step=1):
        super().__init__(message)
        self.step = step                # which sign-up step the problem belongs to


def _int(value, label, lo=None, hi=None, default=None):
    if value in (None, ""):
        if default is not None:
            return default
        raise PortalError(f"{label} is required.")
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise PortalError(f"{label} must be a whole number.")
    if lo is not None and n < lo or hi is not None and n > hi:
        raise PortalError(f"{label} must be between {lo} and {hi}.")
    return n


class PortalFacade:
    def __init__(self, bus, upload_dir):
        self.bus = bus
        self.upload_dir = upload_dir
        os.makedirs(upload_dir, exist_ok=True)

    # ------------------------------------------------------------ accounts
    def _check_account(self, role, email, password, name):
        if role not in ("student", "employer"):
            raise PortalError("Choose whether you are a student or an employer.")
        email, name = (email or "").strip().lower(), (name or "").strip()
        if not name:
            raise PortalError("Enter your name.")
        if not EMAIL_RE.match(email):
            raise PortalError("Enter a valid email address.")
        if len(password or "") < 6:
            raise PortalError("Use a password with at least 6 characters.")
        if UserModel.by_email(email):
            raise PortalError("An account with this email already exists. Try signing in.")
        return email, name

    def register(self, role, email, password, name, **extra):
        email, name = self._check_account(role, email, password, name)
        if role == "employer":
            if not (extra.get("company") or "").strip():
                raise PortalError("Enter your company name.", step=2)
            extra["company"] = extra["company"].strip()
        else:
            extra["semester"] = _int(extra.get("semester"), "Semester", 1, 12, default=None) \
                if extra.get("semester") else None
        user = UserFactory.create(role, email=email, name=name, password=password, **extra)
        uid = user.save()
        self.bus.publish("user_registered", user_id=uid, role=role, name=extra.get("company") or name)
        return uid

    def sign_up(self, role, form, resume=None):
        """Step-by-step sign-up: check everything first, so no half-made account is left behind."""
        self._check_account(role, form.get("email"), form.get("password"), form.get("name"))
        fields = STUDENT_FIELDS if role == "student" else EMPLOYER_FIELDS
        company = (form.get("company") or "").strip()
        if role == "employer" and not company:
            raise PortalError("Enter your company name.", step=2)
        for f in fields:
            if f["required"] and not (form.get(f["name"]) or "").strip():
                raise PortalError(f"Fill in: {f['label']}.", step=f["step"])
        self._clean_fields(fields, form)
        if role == "student":
            self._check_resume(resume, required=True)
        uid = self.register(role, form.get("email"), form.get("password"), form.get("name"),
                            **({"company": company} if role == "employer" else {}))
        if role == "student":
            self.save_student_profile(uid, form, resume)
        else:
            self.save_employer_profile(uid, form)
        return uid

    def _clean_fields(self, fields, form):
        """Validate and tidy profile values according to their field type."""
        out = {}
        for f in fields:
            name, value = f["name"], (form.get(f["name"]) or "").strip()
            try:
                if name == "skills":
                    value = self._clean_skills(value)
                    if f["required"] and (form.get(name) or "").strip() and not value:
                        raise PortalError("Add at least one skill.")
                elif name == "gpa":
                    value = self._gpa(value)
                elif f["kind"] == "number":
                    value = _int(value, f["label"], f["min"], f["max"]) if value else None
                elif f["kind"] == "date" and value:
                    value = date.fromisoformat(value).isoformat()
                elif f["kind"] == "select" and value not in f["options"]:
                    value = ""
                elif f["kind"] == "url" and value:
                    value = value if "://" in value else "https://" + value
                    if not value.lower().startswith(("http://", "https://")):
                        raise PortalError(f"{f['label']} must be a web address.")
                else:
                    value = value[:1200]
            except PortalError as exc:
                exc.step = f["step"]
                raise
            except ValueError:
                raise PortalError(f"Enter a valid date for {f['label'].lower()}.", step=f["step"])
            # number columns may be empty (NULL); newer text columns may not
            if value is None and name not in ("semester", "gpa"):
                value = ""
            out[name] = value
        return out

    @staticmethod
    def _gpa(value):
        try:
            gpa = float(value) if value else None
        except ValueError:
            raise PortalError("GPA must be a number such as 3.4.")
        if gpa is not None and not 0 <= gpa <= 4:
            raise PortalError("GPA must be between 0 and 4.")
        return gpa

    @staticmethod
    def _check_resume(resume, required=False):
        if required and (resume is None or not resume.filename):
            raise PortalError("Upload your resume. It is required.", step=5)
        if resume is not None and resume.filename and not resume.filename.lower().endswith(".pdf"):
            raise PortalError("Upload your resume as a PDF.", step=5)

    def authenticate(self, email, password):
        user = UserModel.verify(email or "", password or "")
        if not user:
            raise PortalError("Email or password is incorrect.")
        if not user["is_active"]:
            raise PortalError("This account is deactivated. Contact the placement office.")
        return user

    def save_student_profile(self, uid, form, resume=None):
        self._check_resume(resume, required=not (UserModel.get(uid) or {}).get("resume_file"))
        name = (form.get("name") or "").strip()
        if not name:
            raise PortalError("Enter your name.")
        UserModel.update_student(uid, name, **self._clean_fields(STUDENT_FIELDS, form))
        if resume is not None and resume.filename:
            fname = f"resume_{uid}_{uuid.uuid4().hex[:8]}.pdf"
            resume.save(os.path.join(self.upload_dir, fname))
            old = UserModel.get(uid).get("resume_file")
            UserModel.set_resume(uid, fname)
            if old and os.path.exists(os.path.join(self.upload_dir, old)):
                os.remove(os.path.join(self.upload_dir, old))

    def save_employer_profile(self, uid, form):
        company = (form.get("company") or "").strip()
        if not company:
            raise PortalError("Enter your company name.")
        UserModel.update_employer(uid, (form.get("name") or "").strip() or company, company=company,
                                  **self._clean_fields(EMPLOYER_FIELDS, form))

    def resume_path_for(self, viewer, student_id):
        """Return the resume file path if ``viewer`` may see it, else None."""
        student = UserModel.get(student_id)
        if not student or not student.get("resume_file"):
            return None
        allowed = viewer["role"] == "admin" or viewer["id"] == student_id
        if viewer["role"] == "employer":
            allowed = any(a["employer_id"] == viewer["id"] for a in ApplicationModel.for_student(student_id))
        return os.path.join(self.upload_dir, student["resume_file"]) if allowed else None

    @staticmethod
    def _clean_skills(text):
        seen, out = set(), []
        for s in (text or "").split(","):
            s = s.strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                out.append(s)
        return ", ".join(out)

    # --------------------------------------------------------- internships
    def _validate_internship(self, f, creating):
        title = (f.get("title") or "").strip()
        desc = (f.get("description") or "").strip()
        if len(title) < 5:
            raise PortalError("Give the role a title of at least 5 characters.")
        if len(desc) < 30:
            raise PortalError("Describe the role in at least 30 characters so students know what to expect.")
        if f.get("category") not in CATEGORIES:
            raise PortalError("Pick a category.")
        if f.get("mode") not in MODES:
            raise PortalError("Pick onsite, hybrid or remote.")
        if not (f.get("location") or "").strip():
            raise PortalError("Enter a location.")
        try:
            deadline = date.fromisoformat(f.get("deadline") or "")
        except ValueError:
            raise PortalError("Enter a valid application deadline.")
        if creating and deadline < date.today():
            raise PortalError("The deadline cannot be in the past.")
        return {
            "title": title, "description": desc, "category": f["category"], "mode": f["mode"],
            "location": f["location"].strip(), "skills": self._clean_skills(f.get("skills", "")),
            "stipend": _int(f.get("stipend"), "Stipend", 0, 1_000_000, default=0),
            "duration_weeks": _int(f.get("duration_weeks"), "Duration", 1, 52),
            "openings": _int(f.get("openings"), "Openings", 1, 100), "deadline": deadline.isoformat(),
        }

    def post_internship(self, employer, form):
        if not employer["approved"]:
            raise PortalError("Your company must be approved by an admin before you can post.")
        data = self._validate_internship(form, creating=True)
        iid = InternshipModel.create(employer["id"], data)
        self.bus.publish("internship_posted", actor_id=employer["id"], internship_id=iid, title=data["title"])
        return iid

    def _owned(self, employer_id, iid):
        item = InternshipModel.get(iid)
        if not item or item["employer_id"] != employer_id:
            raise PortalError("That internship was not found in your postings.")
        return item

    def update_internship(self, employer, iid, form):
        self._owned(employer["id"], iid)
        InternshipModel.update(iid, self._validate_internship(form, creating=False))

    def set_internship_status(self, actor, iid, status):
        item = InternshipModel.get(iid)
        if not item:
            raise PortalError("Internship not found.")
        if actor["role"] == "employer":
            self._owned(actor["id"], iid)
            if status not in ("open", "closed") or item["status"] == "removed":
                raise PortalError("You cannot change this listing.")
        elif actor["role"] != "admin" or status not in ("open", "closed", "removed"):
            raise PortalError("You cannot change this listing.")
        InternshipModel.set_status(iid, status)
        self.bus.publish("internship_status_changed", actor_id=actor["id"], actor_role=actor["role"],
                         internship_id=iid, employer_id=item["employer_id"], title=item["title"], status=status)

    def delete_internship(self, employer, iid):
        item = self._owned(employer["id"], iid)
        if item["applicant_count"]:
            raise PortalError("This internship has applicants, so it can only be closed, not deleted.")
        InternshipModel.delete(iid)
        AuditModel.add(employer["id"], "internship_deleted", f"title={item['title']}")

    def search(self, args, student=None):
        results = list(InternshipModel.search(
            q=args.get("q", "").strip(), category=args.get("category", ""), mode=args.get("mode", ""),
            location=args.get("location", "").strip(), min_stipend=_safe_int(args.get("min_stipend")),
            sort=args.get("sort", "newest")))
        items = [dict(r) for r in results]
        if student:
            for it in items:
                it["match"] = match_score(student.get("skills"), it["skills"])
            if args.get("sort") == "match":
                items.sort(key=lambda x: -(x["match"] if x["match"] is not None else -1))
        return items

    def detail(self, iid, viewer=None):
        item = InternshipModel.get(iid)
        if not item:
            return None
        item = dict(item)
        item["days_left"] = (date.fromisoformat(item["deadline"]) - date.today()).days
        item["applyable"] = item["status"] == "open" and item["approved"] and item["days_left"] >= 0
        item["match"] = item["saved"] = item["application"] = None
        if viewer and viewer["role"] == "student":
            item["match"] = match_score(viewer.get("skills"), item["skills"])
            item["saved"] = InternshipModel.is_saved(viewer["id"], iid)
            item["application"] = ApplicationModel.find(viewer["id"], iid)
        return item

    def toggle_saved(self, student, iid):
        if not InternshipModel.get(iid):
            raise PortalError("Internship not found.")
        return InternshipModel.toggle_saved(student["id"], iid)

    # -------------------------------------------------------- applications
    def apply(self, student, iid, cover_letter):
        item = self.detail(iid)
        if not item or not item["applyable"]:
            raise PortalError("This internship is no longer accepting applications.")
        if ApplicationModel.find(student["id"], iid):
            raise PortalError("You already applied to this internship.")
        cover_letter = (cover_letter or "").strip()
        if len(cover_letter) < 40:
            raise PortalError("Write a cover letter of at least 40 characters. Say why you fit this role.")
        if not student.get("skills") or not student.get("degree"):
            raise PortalError("Complete your profile (degree and skills) before applying.")
        if not student.get("resume_file"):
            raise PortalError("Upload your resume on your profile before applying.")
        aid = ApplicationModel.create(iid, student["id"], cover_letter[:2000])
        self.bus.publish("application_submitted", application_id=aid, internship_id=iid, student_id=student["id"],
                         student_name=student["name"], employer_id=item["employer_id"], title=item["title"])
        return aid

    def change_application_status(self, actor, aid, target, note=""):
        app = ApplicationModel.get(aid)
        if not app:
            raise PortalError("Application not found.")
        if actor["role"] == "employer" and app["employer_id"] != actor["id"]:
            raise PortalError("This application belongs to another employer.")
        if actor["role"] == "student" and app["student_id"] != actor["id"]:
            raise PortalError("This is not your application.")
        if actor["role"] == "admin":
            raise PortalError("Admins cannot change application status.")
        if target not in STATES:
            raise PortalError("Unknown status.")
        try:
            new_state = app["state"].transition(target, actor["role"])   # <- State pattern
        except IllegalTransition as exc:
            raise PortalError(str(exc))
        note = (note or "").strip()[:500]
        ApplicationModel.set_status(aid, app["status"], new_state.name, actor["role"], note)
        self.bus.publish("application_status_changed", actor_id=actor["id"], actor_role=actor["role"],
                         application_id=aid, old=app["status"], new=new_state.name, student_id=app["student_id"],
                         student_name=app["student_name"], employer_id=app["employer_id"], title=app["title"],
                         company=app["company"], note=note)
        # fill every opening -> close the listing automatically
        if new_state.name == "accepted":
            item = InternshipModel.get(app["internship_id"])
            if ApplicationModel.accepted_count(item["id"]) >= item["openings"] and item["status"] == "open":
                self.set_internship_status({"id": item["employer_id"], "role": "employer"}, item["id"], "closed")
        return new_state

    # ----------------------------------------------------------- dashboards
    def student_dashboard(self, student):
        apps = ApplicationModel.for_student(student["id"])
        counts = ApplicationModel.counts_by_status(student_id=student["id"])
        active = sum(c for s, c in counts.items() if not state_for(s).terminal)
        matches = [i for i in self.search({"sort": "match"}, student)
                   if i["match"] and not ApplicationModel.find(student["id"], i["id"])][:3]
        return {"apps": apps, "active": active, "offers": counts.get("offered", 0), "matches": matches,
                "saved_count": len(InternshipModel.saved_ids(student["id"]))}

    def employer_dashboard(self, employer):
        posts = [dict(r) for r in InternshipModel.for_employer(employer["id"])]
        counts = ApplicationModel.counts_by_status(employer_id=employer["id"])
        return {"posts": posts, "counts": counts, "total": sum(counts.values()),
                "to_review": counts.get("submitted", 0)}

    def admin_dashboard(self):
        from ..models.database import Database
        db = Database.instance()
        one = lambda sql: db.one(sql)["c"]
        return {
            "students": one("SELECT COUNT(*) c FROM users WHERE role='student'"),
            "employers": one("SELECT COUNT(*) c FROM users WHERE role='employer'"),
            "open": one("SELECT COUNT(*) c FROM internships WHERE status='open'"),
            "applications": one("SELECT COUNT(*) c FROM applications"),
            "placed": one("SELECT COUNT(*) c FROM applications WHERE status='accepted'"),
            "pending": [e for e in UserModel.list("employer") if not e["approved"]],
            "by_status": ApplicationModel.counts_by_status(),
        }

    # ---------------------------------------------------------------- admin
    def set_employer_approval(self, admin, employer_id, approved):
        emp = UserModel.get(employer_id)
        if not emp or emp["role"] != "employer":
            raise PortalError("Employer not found.")
        UserModel.set_approved(employer_id, approved)
        self.bus.publish("employer_approval_changed", actor_id=admin["id"], employer_id=employer_id,
                         approved=bool(approved), company=emp["company"])

    def set_user_active(self, admin, uid, active):
        user = UserModel.get(uid)
        if not user:
            raise PortalError("User not found.")
        if user["id"] == admin["id"]:
            raise PortalError("You cannot deactivate your own account.")
        UserModel.set_active(uid, active)
        self.bus.publish("user_active_changed", actor_id=admin["id"], user_id=uid, active=bool(active))


def _safe_int(value):
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0
