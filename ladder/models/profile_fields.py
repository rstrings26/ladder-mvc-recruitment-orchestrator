"""One list of profile fields, used by sign-up, the profile pages and validation."""


def F(name, label, kind="text", step=1, required=False, wide=False, **extra):
    return {"name": name, "label": label, "kind": kind, "step": step, "required": required, "wide": wide, **extra}


STUDENT_STEPS = ["Account", "Education", "Skills & experience", "Goals & links", "Resume"]
EMPLOYER_STEPS = ["Account", "Company", "About you"]

STUDENT_FIELDS = [
    F("phone", "Phone", step=1, placeholder="03xx xxxxxxx"),
    F("city", "City", step=1, required=True, placeholder="e.g. Islamabad"),
    F("birth_date", "Date of birth", "date", step=1),
    F("university", "University", step=2, required=True, wide=True),
    F("degree", "Degree", step=2, required=True, placeholder="BS Data Science"),
    F("semester", "Semester", "number", step=2, required=True, min=1, max=12),
    F("gpa", "CGPA", "number", step=2, min=0, max=4, inc="0.01", placeholder="3.40"),
    F("graduation_year", "Graduation year", "number", step=2, min=2000, max=2040, placeholder="2027"),
    F("skills", "Skills", step=3, required=True, wide=True, placeholder="Python, SQL, Figma",
      hint="Separate with commas. They decide your match score."),
    F("languages", "Languages", step=3, placeholder="English, Urdu"),
    F("certifications", "Certificates", step=3, placeholder="Google Data Analytics"),
    F("experience", "Work or volunteer experience", "textarea", step=3, wide=True),
    F("projects", "Projects", "textarea", step=3, wide=True, placeholder="What did you build, and with what?"),
    F("interests", "Fields you want to work in", step=4, wide=True, placeholder="Software, Data & AI"),
    F("preferred_mode", "Preferred work mode", "select", step=4, options=["onsite", "hybrid", "remote"]),
    F("available_from", "Available from", "date", step=4),
    F("linkedin", "LinkedIn", "url", step=4, placeholder="linkedin.com/in/yourname"),
    F("portfolio", "GitHub or portfolio", "url", step=4, placeholder="github.com/yourname"),
    F("bio", "About you", "textarea", step=4, wide=True, placeholder="Two or three sentences about you."),
]

EMPLOYER_FIELDS = [
    F("job_title", "Your job title", step=1, placeholder="HR Manager"),
    F("phone", "Phone", step=1, placeholder="03xx xxxxxxx"),
    F("industry", "Industry", step=2, required=True, placeholder="e.g. Fintech"),
    F("city", "City", step=2, required=True),
    F("company_size", "Company size", "select", step=2, options=["1-10", "11-50", "51-200", "201-500", "500+"]),
    F("founded_year", "Founded in", "number", step=2, min=1800, max=2100),
    F("address", "Office address", step=2, wide=True),
    F("about", "About the company", "textarea", step=3, required=True, wide=True),
    F("perks", "What interns get", "textarea", step=3, wide=True, placeholder="Mentor, flexible hours, certificate"),
    F("website", "Website", "url", step=3, placeholder="yourcompany.com"),
    F("linkedin", "LinkedIn page", "url", step=3, placeholder="linkedin.com/company/name"),
]

# columns added after the first release: (table, column)
NEW_COLUMNS = [("student_profiles", n) for n in (
    "city", "birth_date", "graduation_year", "languages", "certifications", "experience", "projects",
    "interests", "preferred_mode", "available_from", "linkedin", "portfolio")] + [
    ("employer_profiles", n) for n in (
        "job_title", "phone", "company_size", "founded_year", "address", "perks", "linkedin")]
