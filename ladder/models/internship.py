"""Internship listings, search and skill matching."""
from datetime import date

from .database import Database

CATEGORIES = ["Software", "Data & AI", "Design", "Marketing", "Finance", "Engineering", "Business", "Other"]
MODES = ["onsite", "hybrid", "remote"]

_BASE = """
SELECT i.*, e.company, e.city AS company_city, e.industry, e.approved, e.about, e.company_size, e.perks, e.website,
       (SELECT COUNT(*) FROM applications a WHERE a.internship_id = i.id) AS applicant_count
FROM internships i JOIN employer_profiles e ON e.user_id = i.employer_id
"""


def split_skills(text):
    return [s.strip() for s in (text or "").split(",") if s.strip()]


def match_score(student_skills, required_skills):
    """Percent of the listing's required skills that the student has (None if none listed)."""
    need = {s.lower() for s in split_skills(required_skills)}
    if not need:
        return None
    have = {s.lower() for s in split_skills(student_skills)}
    return round(100 * len(need & have) / len(need))


class InternshipModel:
    @staticmethod
    def create(employer_id, f):
        return Database.instance().execute(
            "INSERT INTO internships (employer_id,title,category,description,skills,location,mode,"
            "stipend,duration_weeks,openings,deadline) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (employer_id, f["title"], f["category"], f["description"], f["skills"], f["location"],
             f["mode"], f["stipend"], f["duration_weeks"], f["openings"], f["deadline"]),
        )

    @staticmethod
    def update(iid, f):
        Database.instance().execute(
            "UPDATE internships SET title=?,category=?,description=?,skills=?,location=?,mode=?,"
            "stipend=?,duration_weeks=?,openings=?,deadline=? WHERE id=?",
            (f["title"], f["category"], f["description"], f["skills"], f["location"], f["mode"],
             f["stipend"], f["duration_weeks"], f["openings"], f["deadline"], iid),
        )

    @staticmethod
    def get(iid):
        return Database.instance().one(_BASE + " WHERE i.id = ?", (iid,))

    @staticmethod
    def set_status(iid, status):
        Database.instance().execute("UPDATE internships SET status=? WHERE id=?", (status, iid))

    @staticmethod
    def delete(iid):
        Database.instance().execute("DELETE FROM internships WHERE id=?", (iid,))

    @staticmethod
    def search(q="", category="", mode="", location="", min_stipend=0, sort="newest", limit=60):
        sql = _BASE + " WHERE i.status='open' AND e.approved=1 AND i.deadline >= ?"
        params = [date.today().isoformat()]
        if q:
            sql += " AND (i.title LIKE ? OR i.description LIKE ? OR i.skills LIKE ? OR e.company LIKE ?)"
            params += [f"%{q}%"] * 4
        if category:
            sql += " AND i.category = ?"
            params.append(category)
        if mode:
            sql += " AND i.mode = ?"
            params.append(mode)
        if location:
            sql += " AND i.location LIKE ?"
            params.append(f"%{location}%")
        if min_stipend:
            sql += " AND i.stipend >= ?"
            params.append(min_stipend)
        order = {"stipend": "i.stipend DESC", "deadline": "i.deadline ASC"}.get(sort, "i.id DESC")
        sql += f" ORDER BY {order} LIMIT ?"
        params.append(limit)
        return Database.instance().all(sql, params)

    @staticmethod
    def closing_soon(n=3):
        return Database.instance().all(
            _BASE + " WHERE i.status='open' AND e.approved=1 AND i.deadline >= ?"
            " ORDER BY i.deadline ASC LIMIT ?", (date.today().isoformat(), n))

    @staticmethod
    def for_employer(employer_id):
        return Database.instance().all(_BASE + " WHERE i.employer_id=? ORDER BY i.id DESC", (employer_id,))

    @staticmethod
    def all_for_admin(q=""):
        sql = _BASE
        params = []
        if q:
            sql += " WHERE i.title LIKE ? OR e.company LIKE ?"
            params = [f"%{q}%"] * 2
        return Database.instance().all(sql + " ORDER BY i.id DESC", params)

    @staticmethod
    def categories_in_use():
        rows = Database.instance().all("SELECT DISTINCT category FROM internships WHERE status='open'")
        return [r["category"] for r in rows]

    # -- bookmarks --------------------------------------------------------
    @staticmethod
    def is_saved(student_id, iid):
        return Database.instance().one(
            "SELECT 1 FROM saved_internships WHERE student_id=? AND internship_id=?", (student_id, iid)) is not None

    @staticmethod
    def toggle_saved(student_id, iid):
        db = Database.instance()
        if InternshipModel.is_saved(student_id, iid):
            db.execute("DELETE FROM saved_internships WHERE student_id=? AND internship_id=?", (student_id, iid))
            return False
        db.execute("INSERT INTO saved_internships VALUES (?,?)", (student_id, iid))
        return True

    @staticmethod
    def saved_ids(student_id):
        rows = Database.instance().all("SELECT internship_id FROM saved_internships WHERE student_id=?", (student_id,))
        return {r["internship_id"] for r in rows}

    @staticmethod
    def saved_for(student_id):
        return Database.instance().all(
            _BASE + " JOIN saved_internships s ON s.internship_id = i.id WHERE s.student_id=? ORDER BY i.deadline",
            (student_id,))
