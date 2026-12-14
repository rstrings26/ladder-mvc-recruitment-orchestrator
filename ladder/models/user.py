"""User domain objects and the user model.

DESIGN PATTERN (Creational): FACTORY METHOD
-------------------------------------------
Students, employers and admins are stored in the same ``users`` table but each
needs a different profile row.  ``UserFactory.create(role, ...)`` decides which
concrete ``User`` subclass to build, so callers never write ``if role == ...``
and a new role only needs a new subclass plus one ``register`` call.
"""
from werkzeug.security import check_password_hash, generate_password_hash

from .database import Database
from .profile_fields import EMPLOYER_FIELDS, STUDENT_FIELDS


class User:
    """Product interface: every concrete user knows how to save itself."""

    role = None

    def __init__(self, email, name, password, **profile):
        self.email = email.strip().lower()
        self.name = name.strip()
        self.password = password
        self.profile = profile

    def save(self):
        db = Database.instance()
        uid = db.execute(
            "INSERT INTO users (email, password_hash, role, name) VALUES (?,?,?,?)",
            (self.email, generate_password_hash(self.password), self.role, self.name),
        )
        self._save_profile(db, uid)
        return uid

    def _save_profile(self, db, uid):
        """Hook: subclasses create their role-specific profile row."""


class Student(User):
    role = "student"

    def _save_profile(self, db, uid):
        p = self.profile
        db.execute(
            "INSERT INTO student_profiles (user_id, university, degree, semester, skills)"
            " VALUES (?,?,?,?,?)",
            (uid, p.get("university", ""), p.get("degree", ""), p.get("semester"), p.get("skills", "")),
        )


class Employer(User):
    role = "employer"

    def _save_profile(self, db, uid):
        p = self.profile
        db.execute(
            "INSERT INTO employer_profiles (user_id, company, industry, city, website, about, approved)"
            " VALUES (?,?,?,?,?,?,?)",
            (uid, p.get("company", self.name), p.get("industry", ""), p.get("city", ""),
             p.get("website", ""), p.get("about", ""), 1 if p.get("approved") else 0),
        )


class Admin(User):
    role = "admin"


class UserFactory:
    """Creator: maps a role name to the concrete class."""

    _registry = {}

    @classmethod
    def register(cls, role, user_class):
        cls._registry[role] = user_class

    @classmethod
    def create(cls, role, **kwargs):
        try:
            return cls._registry[role](**kwargs)
        except KeyError:
            raise ValueError(f"Unknown role: {role}")


UserFactory.register("student", Student)
UserFactory.register("employer", Employer)
UserFactory.register("admin", Admin)


class UserModel:
    """Read / update access for users and their profiles."""

    @staticmethod
    def get(uid):
        db = Database.instance()
        row = db.one("SELECT * FROM users WHERE id = ?", (uid,))
        return UserModel._merge(row)

    @staticmethod
    def by_email(email):
        db = Database.instance()
        row = db.one("SELECT * FROM users WHERE email = ?", (email.strip().lower(),))
        return UserModel._merge(row, keep_hash=True)

    @staticmethod
    def _merge(row, keep_hash=False):
        if row is None:
            return None
        db = Database.instance()
        data = dict(row)
        if not keep_hash:
            data.pop("password_hash", None)
        table = {"student": "student_profiles", "employer": "employer_profiles"}.get(data["role"])
        if table:
            prof = db.one(f"SELECT * FROM {table} WHERE user_id = ?", (data["id"],))
            if prof:
                data.update({k: prof[k] for k in prof.keys() if k != "user_id"})
        return data

    @staticmethod
    def verify(email, password):
        user = UserModel.by_email(email)
        if user and check_password_hash(user["password_hash"], password):
            user.pop("password_hash")
            return user
        return None

    @staticmethod
    def list(role=None, q=None):
        sql = ("SELECT u.*, e.company, e.approved FROM users u"
               " LEFT JOIN employer_profiles e ON e.user_id = u.id WHERE 1=1")
        params = []
        if role:
            sql += " AND u.role = ?"
            params.append(role)
        if q:
            sql += " AND (u.name LIKE ? OR u.email LIKE ? OR e.company LIKE ?)"
            params += [f"%{q}%"] * 3
        sql += " ORDER BY u.created_at DESC, u.id DESC"
        return Database.instance().all(sql, params)

    @staticmethod
    def update_student(uid, name, **f):
        UserModel._update_profile(uid, name, "student_profiles", [x["name"] for x in STUDENT_FIELDS], f)

    @staticmethod
    def _update_profile(uid, name, table, columns, values):
        """``table`` and ``columns`` are constants from this code, never user input."""
        db = Database.instance()
        db.execute("UPDATE users SET name = ? WHERE id = ?", (name, uid))
        sets = ", ".join(f"{c}=?" for c in columns)
        db.execute(f"UPDATE {table} SET {sets} WHERE user_id=?", [values[c] for c in columns] + [uid])

    @staticmethod
    def set_resume(uid, filename):
        Database.instance().execute("UPDATE student_profiles SET resume_file=? WHERE user_id=?", (filename, uid))

    @staticmethod
    def update_employer(uid, name, **f):
        columns = ["company"] + [x["name"] for x in EMPLOYER_FIELDS]
        UserModel._update_profile(uid, name, "employer_profiles", columns, f)

    @staticmethod
    def set_approved(uid, approved):
        Database.instance().execute("UPDATE employer_profiles SET approved=? WHERE user_id=?", (1 if approved else 0, uid))

    @staticmethod
    def set_active(uid, active):
        Database.instance().execute("UPDATE users SET is_active=? WHERE id=?", (1 if active else 0, uid))

    @staticmethod
    def admin_ids():
        return [r["id"] for r in Database.instance().all("SELECT id FROM users WHERE role='admin' AND is_active=1")]
