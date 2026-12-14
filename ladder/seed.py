"""Demo data so the portal is never empty on first launch.

Everything goes through the same facade the web app uses, so the demo rows
also exercise validation, the State objects and the observers.
"""
import os
from datetime import date, timedelta

from .models.user import UserFactory
from .services.facade import PortalError

DEMO_PASSWORD = "ladder123"


def _d(days):
    return (date.today() + timedelta(days=days)).isoformat()


def seed(facade):
    UserFactory.create("admin", email="admin@ladder.test", name="Placement Office",
                       password=os.environ.get("LADDER_ADMIN_PASSWORD") or "admin123").save()

    employers = [
        ("Nadia Rahim", "hr@northwind.test", dict(company="Northwind Labs", industry="Software", city="Islamabad",
         about="Product studio building logistics software for South Asian retailers.")),
        ("Faisal Qureshi", "talent@brightpay.test", dict(company="BrightPay", industry="Fintech", city="Lahore",
         about="Digital payments for small merchants. Small teams, fast shipping.")),
        ("Sana Iqbal", "people@clearview.test", dict(company="Clearview Analytics", industry="Data & AI", city="Karachi",
         about="We turn messy operational data into decisions for telecom and health clients.")),
        ("Omar Siddiqui", "jobs@pixelmill.test", dict(company="Pixel Mill", industry="Design", city="Islamabad",
         about="Brand and product design studio working with early-stage startups.")),
    ]
    ids = {}
    for name, email, extra in employers:
        ids[extra["company"]] = facade.register("employer", email, DEMO_PASSWORD, name, **extra)
    from .models.user import UserModel
    admin = UserModel.by_email("admin@ladder.test")
    for company in ("Northwind Labs", "BrightPay", "Clearview Analytics"):
        facade.set_employer_approval(admin, ids[company], True)   # Pixel Mill stays pending for the demo

    def emp(company):
        return UserModel.get(ids[company])

    listings = [
        ("Northwind Labs", dict(title="Backend Developer Intern", category="Software", location="Islamabad", mode="hybrid",
         stipend=40000, duration_weeks=10, openings=2, deadline=_d(21), skills="Python, Flask, SQL, Git",
         description="Work with our platform team on REST APIs for a warehouse-tracking product. You will ship real features, write tests and join code reviews from week one.")),
        ("Northwind Labs", dict(title="QA Automation Intern", category="Software", location="Islamabad", mode="onsite",
         stipend=30000, duration_weeks=8, openings=1, deadline=_d(9), skills="Python, Selenium, Testing",
         description="Help us build automated regression suites for our web apps and report defects with clear reproduction steps.")),
        ("BrightPay", dict(title="Mobile App Intern (Flutter)", category="Software", location="Lahore", mode="onsite",
         stipend=45000, duration_weeks=12, openings=2, deadline=_d(30), skills="Dart, Flutter, Firebase, UI",
         description="Build merchant-facing screens for our payments app. You will pair with a senior engineer and own a small feature end to end.")),
        ("BrightPay", dict(title="Risk & Fraud Analyst Intern", category="Finance", location="Lahore", mode="hybrid",
         stipend=35000, duration_weeks=8, openings=1, deadline=_d(14), skills="Excel, SQL, Statistics",
         description="Review suspicious transaction patterns, build simple dashboards and recommend rule changes to the risk team.")),
        ("Clearview Analytics", dict(title="Data Science Intern", category="Data & AI", location="Karachi", mode="remote",
         stipend=50000, duration_weeks=12, openings=2, deadline=_d(25), skills="Python, Pandas, Machine Learning, SQL",
         description="Model customer churn for a telecom client: clean data, engineer features, train models and present findings to the account team.")),
        ("Clearview Analytics", dict(title="BI Dashboard Intern", category="Data & AI", location="Karachi", mode="hybrid",
         stipend=0, duration_weeks=6, openings=1, deadline=_d(5), skills="Power BI, SQL, Excel",
         description="Create hospital operations dashboards in Power BI and document the data definitions behind each chart.")),
    ]
    iids = {}
    for company, data in listings:
        iids[data["title"]] = facade.post_internship(emp(company), data)

    students = [
        ("Zara Khan", "zara@student.test", dict(university="Bahria University, Islamabad", degree="BS Data Science", semester=5,
         skills="Python, Pandas, SQL, Machine Learning")),
        ("Ali Raza", "ali@student.test", dict(university="Bahria University, Islamabad", degree="BS Computer Science", semester=6,
         skills="Python, Flask, SQL, Git")),
        ("Maryam Tariq", "maryam@student.test", dict(university="Bahria University, Islamabad", degree="BS Software Engineering", semester=4,
         skills="Dart, Flutter, Firebase")),
    ]
    sids = {}
    for name, email, extra in students:
        sids[name] = facade.register("student", email, DEMO_PASSWORD, name, **extra)

    def stu(n):
        return UserModel.get(sids[n])

    add_demo_resumes(facade)          # applying needs a resume

    letter = ("I am a student with hands-on project experience in this area and I would love to apply it on a real team. "
              "I learn quickly, communicate clearly and can commit to the full duration.")

    a1 = facade.apply(stu("Ali Raza"), iids["Backend Developer Intern"], letter)
    a2 = facade.apply(stu("Zara Khan"), iids["Data Science Intern"], letter)
    a3 = facade.apply(stu("Maryam Tariq"), iids["Mobile App Intern (Flutter)"], letter)
    a4 = facade.apply(stu("Zara Khan"), iids["BI Dashboard Intern"], letter)
    a5 = facade.apply(stu("Ali Raza"), iids["QA Automation Intern"], letter)

    nw, cv, bp = emp("Northwind Labs"), emp("Clearview Analytics"), emp("BrightPay")
    for actor, aid, target in (
        (nw, a1, "under_review"), (nw, a1, "shortlisted"), (nw, a1, "interview"),
        (cv, a2, "under_review"), (cv, a2, "shortlisted"),
        (bp, a3, "under_review"), (bp, a3, "shortlisted"), (bp, a3, "interview"), (bp, a3, "offered"),
        (cv, a4, "rejected"),
    ):
        facade.change_application_status(actor, aid, target)
    top_up(facade)
    return True


def _sample_pdf(lines):
    """A tiny one-page PDF, so demo students have a resume to show."""
    text = "BT /F1 13 Tf 60 780 Td 20 TL " + " ".join(
        "(%s) Tj T*" % line.replace("\\", "").replace("(", "[").replace(")", "]") for line in lines) + " ET"
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R"
               " /Resources << /Font << /F1 5 0 R >> >> >>",
               "<< /Length %d >>\nstream\n%s\nendstream" % (len(text), text),
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1", "replace")
    table = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    return out + f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF\n".encode()


def add_demo_resumes(facade):
    """Give each demo student a sample resume if they have none. Safe to run again."""
    from .models.user import UserModel
    for email in ("ali@student.test", "zara@student.test", "maryam@student.test"):
        user = UserModel.by_email(email)
        if not user:
            continue
        user = UserModel.get(user["id"])
        name = user.get("resume_file")
        if name and os.path.exists(os.path.join(facade.upload_dir, name)):
            continue
        name = f"resume_{user['id']}_sample.pdf"
        with open(os.path.join(facade.upload_dir, name), "wb") as fh:
            fh.write(_sample_pdf([user["name"], "SAMPLE RESUME (demo data)", "",
                                  f"{user.get('degree', '')}, semester {user.get('semester', '')}",
                                  user.get("university", ""), "", "Skills: " + user.get("skills", "")]))
        UserModel.set_resume(user["id"], name)


def top_up(facade):
    """Add the extra sample data. Safe to run again: it only adds what is missing."""
    from .models.database import Database
    from .models.user import UserModel
    db = Database.instance()
    admin = UserModel.by_email("admin@ladder.test")
    if not admin:
        return

    def fill(table, email, values):
        user = UserModel.by_email(email)
        if not user:
            return
        for column, value in values.items():     # column names are the constants below
            db.execute(f"UPDATE {table} SET {column}=? WHERE user_id=? AND ({column} IS NULL OR {column}='')",
                       (value, user["id"]))

    new_companies = [
        ("Hina Malik", "careers@greengrid.test", dict(company="GreenGrid Energy"),
         dict(industry="Clean energy", city="Lahore", about="Solar monitoring software for homes and factories.")),
        ("Bilal Ahmed", "team@medisoft.test", dict(company="MediSoft"),
         dict(industry="Health tech", city="Islamabad", about="Appointment and records software for clinics.")),
    ]
    for name, email, extra, profile in new_companies:
        if not UserModel.by_email(email):
            uid = facade.register("employer", email, DEMO_PASSWORD, name, **extra)
            facade.set_employer_approval(admin, uid, True)
            fill("employer_profiles", email, profile)

    companies = {
        "hr@northwind.test": ("HR Manager", "11-50", "2018", "northwind.test"),
        "talent@brightpay.test": ("Talent Lead", "51-200", "2020", "brightpay.test"),
        "people@clearview.test": ("People Partner", "51-200", "2016", "clearview.test"),
        "careers@greengrid.test": ("Recruiter", "11-50", "2021", "greengrid.test"),
        "team@medisoft.test": ("Founder", "1-10", "2022", "medisoft.test"),
    }
    for email, (title, size, year, site) in companies.items():
        fill("employer_profiles", email, {
            "job_title": title, "company_size": size, "founded_year": year, "website": "https://" + site,
            "perks": "A named mentor, flexible hours and a completion certificate."})

    students = {
        "ali@student.test": ("Islamabad", "3.45", "2027", "Inventory API built with Flask and SQL.", "Software"),
        "zara@student.test": ("Rawalpindi", "3.72", "2028", "Churn prediction model using Pandas.", "Data & AI"),
        "maryam@student.test": ("Islamabad", "3.30", "2028", "Expense tracker app in Flutter.", "Software"),
    }
    for email, (city, gpa, year, project, interest) in students.items():
        fill("student_profiles", email, {
            "city": city, "gpa": float(gpa), "graduation_year": year, "projects": project, "interests": interest,
            "languages": "English, Urdu", "preferred_mode": "hybrid",
            "experience": "Volunteer at the university tech society.",
            "bio": "Keen to learn on a real team and ship something useful this semester."})

    extra_jobs = [
        ("hr@northwind.test", "Frontend Developer Intern", "Software", "Islamabad", "hybrid", 35000, 10, 2, 18, "HTML, CSS, JavaScript, React"),
        ("hr@northwind.test", "DevOps Intern", "Engineering", "Islamabad", "remote", 40000, 12, 1, 27, "Linux, Docker, Git"),
        ("talent@brightpay.test", "Product Marketing Intern", "Marketing", "Lahore", "hybrid", 25000, 8, 2, 16, "Writing, SEO, Social Media"),
        ("talent@brightpay.test", "Customer Success Intern", "Business", "Lahore", "onsite", 22000, 8, 3, 23, "Communication, Excel"),
        ("people@clearview.test", "Data Analyst Intern", "Data & AI", "Karachi", "remote", 30000, 10, 2, 20, "SQL, Excel, Power BI"),
        ("careers@greengrid.test", "IoT Engineering Intern", "Engineering", "Lahore", "onsite", 38000, 12, 2, 29, "C++, Arduino, Python"),
        ("careers@greengrid.test", "Accounts Intern", "Finance", "Lahore", "onsite", 20000, 6, 1, 12, "Excel, Accounting"),
        ("team@medisoft.test", "UI/UX Design Intern", "Design", "Islamabad", "remote", 28000, 8, 1, 19, "Figma, UI, Research"),
        ("team@medisoft.test", "Python Developer Intern", "Software", "Islamabad", "hybrid", 42000, 12, 2, 33, "Python, Flask, SQL"),
        ("hr@northwind.test", "Cloud Support Intern", "Engineering", "Islamabad", "hybrid", 32000, 10, 2, 22, "Linux, AWS, Networking"),
        ("hr@northwind.test", "Technical Writer Intern", "Other", "Islamabad", "remote", 18000, 8, 1, 15, "Writing, Markdown, Git"),
        ("hr@northwind.test", "Cyber Security Intern", "Software", "Rawalpindi", "onsite", 38000, 12, 2, 31, "Networking, Linux, Python"),
        ("talent@brightpay.test", "Business Analyst Intern", "Business", "Lahore", "hybrid", 30000, 10, 2, 26, "Excel, SQL, Communication"),
        ("talent@brightpay.test", "Android Developer Intern", "Software", "Lahore", "onsite", 40000, 12, 2, 34, "Kotlin, Java, Git"),
        ("talent@brightpay.test", "Finance Operations Intern", "Finance", "Lahore", "onsite", 26000, 8, 2, 13, "Excel, Accounting"),
        ("people@clearview.test", "Machine Learning Intern", "Data & AI", "Karachi", "remote", 55000, 12, 1, 28, "Python, Machine Learning, Pandas"),
        ("people@clearview.test", "Database Intern", "Engineering", "Karachi", "hybrid", 33000, 10, 1, 17, "SQL, PostgreSQL, Linux"),
        ("careers@greengrid.test", "Electrical Design Intern", "Engineering", "Lahore", "onsite", 30000, 8, 2, 24, "AutoCAD, MATLAB"),
        ("careers@greengrid.test", "Social Media Intern", "Marketing", "Lahore", "remote", 15000, 6, 2, 11, "Social Media, Canva, Writing"),
        ("careers@greengrid.test", "Project Coordinator Intern", "Business", "Faisalabad", "hybrid", 24000, 10, 1, 21, "Communication, Excel"),
        ("team@medisoft.test", "Graphic Design Intern", "Design", "Islamabad", "hybrid", 22000, 8, 2, 25, "Figma, Illustrator, Canva"),
        ("team@medisoft.test", "Software QA Intern", "Software", "Islamabad", "onsite", 28000, 8, 2, 30, "Testing, Selenium, SQL"),
        ("team@medisoft.test", "Digital Marketing Intern", "Marketing", "Peshawar", "remote", 20000, 8, 1, 14, "SEO, Writing, Social Media"),
    ]
    for email, title, category, city, mode, pay, weeks, openings, days, skills in extra_jobs:
        company = UserModel.by_email(email)
        if not company or db.one("SELECT 1 FROM internships WHERE title=?", (title,)):
            continue
        facade.post_internship(UserModel.get(company["id"]), dict(
            title=title, category=category, location=city, mode=mode, stipend=pay, duration_weeks=weeks,
            openings=openings, deadline=_d(days), skills=skills,
            description=f"Join {company['company']} for {weeks} weeks as a {title.lower()}. You will work on real tasks with a mentor and present your work at the end."))
