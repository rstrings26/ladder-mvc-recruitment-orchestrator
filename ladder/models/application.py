"""Applications, their history, notifications and the audit log."""
from .application_state import ROUTE, state_for
from .database import Database

_DETAIL = """
SELECT a.*, i.title, i.employer_id, i.location, i.mode, i.stipend, i.deadline, i.status AS internship_status, i.skills AS required_skills,
       e.company, eu.email AS employer_email, u.name AS student_name, u.email AS student_email,
       s.university, s.degree, s.semester, s.gpa, s.skills AS student_skills, s.bio, s.phone, s.resume_file,
       s.city, s.birth_date, s.graduation_year, s.languages, s.certifications, s.experience, s.projects,
       s.interests, s.preferred_mode, s.available_from, s.linkedin, s.portfolio
FROM applications a
JOIN internships i ON i.id = a.internship_id
JOIN employer_profiles e ON e.user_id = i.employer_id
JOIN users eu ON eu.id = i.employer_id
JOIN users u ON u.id = a.student_id
JOIN student_profiles s ON s.user_id = a.student_id
"""


class ApplicationModel:
    @staticmethod
    def create(internship_id, student_id, cover_letter):
        db = Database.instance()
        aid = db.execute("INSERT INTO applications (internship_id, student_id, cover_letter) VALUES (?,?,?)",
                         (internship_id, student_id, cover_letter))
        ApplicationModel.log(aid, None, "submitted", "student", "")
        return aid

    @staticmethod
    def get(aid):
        row = Database.instance().one(_DETAIL + " WHERE a.id = ?", (aid,))
        return ApplicationModel._decorate(row)

    @staticmethod
    def find(student_id, internship_id):
        return Database.instance().one(
            "SELECT * FROM applications WHERE student_id=? AND internship_id=?", (student_id, internship_id))

    @staticmethod
    def for_student(student_id):
        rows = Database.instance().all(_DETAIL + " WHERE a.student_id=? ORDER BY a.updated_at DESC, a.id DESC", (student_id,))
        return [ApplicationModel._decorate(r) for r in rows]

    @staticmethod
    def for_internship(internship_id, status=""):
        sql = _DETAIL + " WHERE a.internship_id=?"
        params = [internship_id]
        if status:
            sql += " AND a.status=?"
            params.append(status)
        rows = Database.instance().all(sql + " ORDER BY a.created_at DESC, a.id DESC", params)
        return [ApplicationModel._decorate(r) for r in rows]

    @staticmethod
    def set_status(aid, old, new, role, note=""):
        db = Database.instance()
        db.execute("UPDATE applications SET status=?, employer_note=CASE WHEN ?<>'' THEN ? ELSE employer_note END,"
                   " updated_at=datetime('now') WHERE id=?", (new, note, note, aid))
        ApplicationModel.log(aid, old, new, role, note)

    @staticmethod
    def log(aid, old, new, role, note):
        Database.instance().execute(
            "INSERT INTO application_history (application_id, from_status, to_status, actor_role, note)"
            " VALUES (?,?,?,?,?)", (aid, old, new, role, note))

    @staticmethod
    def history(aid):
        return Database.instance().all(
            "SELECT * FROM application_history WHERE application_id=? ORDER BY id", (aid,))

    @staticmethod
    def accepted_count(internship_id):
        return Database.instance().one(
            "SELECT COUNT(*) c FROM applications WHERE internship_id=? AND status='accepted'", (internship_id,))["c"]

    @staticmethod
    def counts_by_status(employer_id=None, student_id=None):
        sql = "SELECT a.status, COUNT(*) c FROM applications a JOIN internships i ON i.id=a.internship_id WHERE 1=1"
        params = []
        if employer_id:
            sql += " AND i.employer_id=?"
            params.append(employer_id)
        if student_id:
            sql += " AND a.student_id=?"
            params.append(student_id)
        return {r["status"]: r["c"] for r in Database.instance().all(sql + " GROUP BY a.status", params)}

    @staticmethod
    def _decorate(row):
        """Attach the State object, route progress and history to a row."""
        if row is None:
            return None
        d = dict(row)
        d["state"] = state_for(d["status"])
        hist = ApplicationModel.history(d["id"])
        d["history"] = hist
        reached = {h["to_status"] for h in hist}
        d["route"] = [{"name": n, "reached": n in reached, "current": n == d["status"]} for n in ROUTE]
        return d


class NotificationModel:
    @staticmethod
    def add(user_id, message, link=""):
        Database.instance().execute("INSERT INTO notifications (user_id,message,link) VALUES (?,?,?)",
                                    (user_id, message, link))

    @staticmethod
    def for_user(user_id, limit=50):
        return Database.instance().all(
            "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT ?", (user_id, limit))

    @staticmethod
    def unread_count(user_id):
        return Database.instance().one(
            "SELECT COUNT(*) c FROM notifications WHERE user_id=? AND is_read=0", (user_id,))["c"]

    @staticmethod
    def mark_all_read(user_id):
        Database.instance().execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user_id,))

    @staticmethod
    def open(user_id, nid):
        db = Database.instance()
        row = db.one("SELECT * FROM notifications WHERE id=? AND user_id=?", (nid, user_id))
        if row:
            db.execute("UPDATE notifications SET is_read=1 WHERE id=?", (nid,))
        return row


class AuditModel:
    @staticmethod
    def add(actor_id, event, detail=""):
        Database.instance().execute("INSERT INTO audit_log (actor_id,event,detail) VALUES (?,?,?)",
                                    (actor_id, event, detail))

    @staticmethod
    def recent(limit=100):
        return Database.instance().all(
            "SELECT l.*, u.name AS actor_name FROM audit_log l LEFT JOIN users u ON u.id=l.actor_id"
            " ORDER BY l.id DESC LIMIT ?", (limit,))
