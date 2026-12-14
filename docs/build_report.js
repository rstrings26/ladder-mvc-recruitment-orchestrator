// Builds docs/Ladder_Project_Report.docx  (run: NODE_PATH=$(npm root -g) node docs/build_report.js)
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  ImageRun, Footer, Header, PageNumber, AlignmentType, LevelFormat, HeadingLevel, PageOrientation, PageBreak,
} = require("docx");

const ROOT = path.resolve(__dirname, "..");
const UML = path.join(ROOT, "docs", "uml");
const SHOTS = "/tmp/claude-0/pl/shots";
const NAVY = "101535", COBALT = "2F45FF", LINE = "D6DBEE", HEAD_BG = "E6EAFF", CODE_BG = "F4F6FC";
const FULL = 9638;                       // A4 portrait content width (DXA) with 0.79in margins

// ---------- helpers ----------
function runs(text, base = {}) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).filter(Boolean).map((t) => {
    if (t.startsWith("**")) return new TextRun({ ...base, text: t.slice(2, -2), bold: true });
    if (t.startsWith("`")) return new TextRun({ ...base, text: t.slice(1, -1), font: "Consolas", size: (base.size || 22) - 2 });
    return new TextRun({ ...base, text: t });
  });
}
const p = (text, o = {}) => new Paragraph({
  children: runs(text, o.run || {}), alignment: o.align, keepNext: o.keepNext,
  spacing: { before: o.before ?? 0, after: o.after ?? 120, line: 288 }, indent: o.indent,
});
const h1 = (t, pageBreak = false) => new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: pageBreak, children: [new TextRun(t)] });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const h3 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] });
const bullets = (items, ref = "bul") => items.map((t) => new Paragraph({
  numbering: { reference: ref, level: 0 }, children: runs(t), spacing: { after: 60, line: 276 } }));
const numbered = (items, ref) => items.map((t) => new Paragraph({
  numbering: { reference: ref, level: 0 }, children: runs(t), spacing: { after: 60, line: 276 } }));

const border = { style: BorderStyle.SINGLE, size: 4, color: LINE };
const borders = { top: border, bottom: border, left: border, right: border };
function cell(text, w, o = {}) {
  const paras = (Array.isArray(text) ? text : [text]).map((t) => new Paragraph({
    children: runs(String(t), { size: o.size || 20, bold: o.bold, color: o.color }), spacing: { after: 40 } }));
  return new TableCell({
    borders, width: { size: w, type: WidthType.DXA }, children: paras,
    shading: o.fill ? { fill: o.fill, type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 70, bottom: 70, left: 110, right: 110 },
  });
}
function table(widths, header, rows, o = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const trs = [];
  if (header) trs.push(new TableRow({ tableHeader: true, cantSplit: true,
    children: header.map((h, i) => cell(h, widths[i], { fill: HEAD_BG, bold: true })) }));
  rows.forEach((r) => trs.push(new TableRow({ cantSplit: true,
    children: r.map((c, i) => cell(c, widths[i], { fill: o.firstColFill && i === 0 ? CODE_BG : undefined,
      bold: o.firstColBold && i === 0 })) })));
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths, rows: trs });
}
const spacer = (n = 120) => new Paragraph({ spacing: { after: n }, children: [] });

function code(text) {
  const lines = text.replace(/\s+$/, "").split("\n");
  return lines.map((ln, i) => new Paragraph({
    keepLines: true, spacing: { after: 0, line: 240 },
    shading: { fill: CODE_BG, type: ShadingType.CLEAR, color: "auto" },
    border: { left: { style: BorderStyle.SINGLE, size: 18, color: COBALT, space: 6 } },
    indent: { left: 140 },
    children: [new TextRun({ text: ln === "" ? " " : ln, font: "Consolas", size: 17 })],
  })).concat([spacer(160)]);
}
function snip(file, startRe, endRe) {
  const lines = fs.readFileSync(path.join(ROOT, file), "utf8").split("\n");
  const s = lines.findIndex((l) => new RegExp(startRe).test(l));
  if (s < 0) throw new Error("snippet start not found: " + startRe + " in " + file);
  let e = lines.length;
  if (endRe) { for (let i = s + 1; i < lines.length; i++) if (new RegExp(endRe).test(lines[i])) { e = i; break; } }
  return lines.slice(s, e).join("\n");
}
function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}
let figNo = 0;
function figure(file, caption, maxW, maxH) {
  const { w, h } = pngSize(file);
  const k = Math.min(maxW / w, maxH / h, 1.0);
  figNo += 1;
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 80, after: 60 },
      children: [new ImageRun({ type: "png", data: fs.readFileSync(file),
        transformation: { width: Math.round(w * k), height: Math.round(h * k) },
        altText: { title: caption, description: caption, name: path.basename(file) } })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 },
      children: [new TextRun({ text: `Figure ${figNo}: ${caption}`, italics: true, size: 19, color: "566086" })] }),
  ];
}
const uml = (f) => path.join(UML, f);
const shot = (f) => path.join(SHOTS, f);

// ---------- cover ----------
function cover() {
  const c = (t, size, o = {}) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: o.after ?? 100 },
    children: [new TextRun({ text: t, size, bold: o.bold, color: o.color || NAVY })] });
  const noBorder = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
  const nb = { top: noBorder, bottom: noBorder, left: noBorder, right: noBorder };
  const infoRow = (a, b) => new TableRow({ children: [
    new TableCell({ borders: borders, width: { size: 3000, type: WidthType.DXA }, shading: { fill: HEAD_BG, type: ShadingType.CLEAR, color: "auto" },
      margins: { top: 90, bottom: 90, left: 140, right: 140 }, children: [new Paragraph({ children: [new TextRun({ text: a, bold: true, size: 22 })] })] }),
    new TableCell({ borders: borders, width: { size: 6000, type: WidthType.DXA },
      margins: { top: 90, bottom: 90, left: 140, right: 140 }, children: [new Paragraph({ children: [new TextRun({ text: b, size: 22 })] })] }),
  ] });
  return [
    spacer(600),
    c("Bahria University, Islamabad Campus", 32, { bold: true }),
    c("Department of Computer Science", 26),
    spacer(500),
    c("Software Design & Architecture Lab", 28, { color: "566086" }),
    c("Project Report, Fall 2026", 24, { color: "566086", after: 500 }),
    c("Ladder", 96, { bold: true, color: COBALT, after: 0 }),
    c("Student Career & Internship Portal", 40, { bold: true, after: 120 }),
    c("Manage internship opportunities, student applications, and employer profiles.", 24, { color: "566086", after: 600 }),
    new Table({ width: { size: 9000, type: WidthType.DXA }, columnWidths: [3000, 6000], alignment: AlignmentType.CENTER, rows: [
      infoRow("Project topic", "No. 15: Student Career & Internship Portal"),
      infoRow("Course code", "____________________"),
      infoRow("Instructor", "Aima Zahoor"),
      infoRow("Submission", "Assignment # 4, deadline 12-12-2026"),
      infoRow("Group member 1", "Name: ____________________   Enrollment: ____________"),
      infoRow("Group member 2", "Name: ____________________   Enrollment: ____________"),
      infoRow("Group member 3", "Name: ____________________   Enrollment: ____________"),
    ] }),
  ];
}

// ---------- content ----------
const body1 = [];
const push = (...x) => x.flat().forEach((i) => body1.push(i));

push(
  h1("Contents"),
  ...bullets([
    "**1  Project overview**",
    "**2  Task 1: Requirements analysis** (stakeholders, functional and non-functional requirements, scope)",
    "**3  Task 2: UML modelling with PlantUML** (use case, class, sequence, activity, state machine, ER)",
    "**4  Task 3: Software architecture** (MVC with a facade and event bus)",
    "**5  Task 4: Design patterns** (Singleton, Factory Method, Facade, Observer, State)",
    "**6  Task 5: Software implementation** (structure, running, screens, testing, consistency)",
    "**7  Conclusion, limitations and future work**",
    "**References**",
    "**Appendix A  Viva preparation notes**",
  ]),
  p("Source code, PlantUML sources (`docs/uml/*.puml`) and rendered diagrams (`docs/uml/*.png`) are delivered with this report. Every diagram, pattern description and code listing in this document was produced from the files in that project, so the report, UML and implementation match.", { before: 120 }),

  // ---------------- 1 overview
  h1("1  Project overview", true),
  p("**Ladder** is a web portal that connects university students with internship opportunities. Students browse and apply, employers publish roles and review applicants, and the placement office approves companies and oversees the whole process."),
  h3("The problem"),
  p("Internships are usually advertised through scattered channels: noticeboards, group chats and email. Students cannot compare roles or see where an application stands. Employers receive unstructured email and cannot easily move candidates through a hiring process. The placement office has no overview of which companies are active or how many students are placed."),
  h3("Objectives"),
  ...bullets([
    "Give students one searchable board of verified internships with a clear, trackable application process.",
    "Give employers a structured way to publish roles and move applicants from review to offer.",
    "Give the placement office control over which employers and listings are visible, plus an audit trail.",
    "Keep every important event visible to the right person through notifications.",
    "Demonstrate sound software design: a clear architecture (MVC) and five design patterns working together in real code.",
  ]),
  h3("Technology at a glance"),
  table([2600, 7038], ["Concern", "Choice"], [
    ["Language and framework", "Python 3 with Flask (controllers via blueprints, Jinja2 templates as views)"],
    ["Persistence", "SQLite through Python's built-in `sqlite3` module (no ORM, no server to install)"],
    ["Front end", "Server-rendered HTML, one hand-written CSS file, a small JavaScript file for progressive enhancement"],
    ["UML", "PlantUML (sources and PNG renders included)"],
    ["Testing", "Python `unittest` with the Flask test client (23 automated tests)"],
  ], { firstColBold: true }),

  // ---------------- 2 Task 1
  h1("2  Task 1: Requirements analysis", true),
  h2("2.1  System overview and objectives"),
  p("Ladder supports the complete internship life-cycle inside a university: an employer registers and is approved, publishes an internship, students discover it and apply, the employer moves each application through defined stages, and the student accepts an offer. Notifications and an audit log keep all parties informed and accountable. The objectives are those listed in Section 1."),
  h2("2.2  Stakeholders and user roles"),
  table([1700, 3900, 4038], ["Role", "Description", "Main goals"], [
    ["Visitor", "Anyone who has not signed in.", "Browse and search internships, read details, register."],
    ["Student", "A registered university student. Primary user.", "Find suitable internships, apply, track progress, accept an offer."],
    ["Employer", "A company representative. Needs admin approval before posting.", "Publish roles, review applicants, make offers, manage company profile."],
    ["Admin (placement office)", "University staff with oversight rights. Created by seed data, cannot self-register.", "Approve employers, remove inappropriate listings, manage accounts, monitor activity."],
    ["University / instructor", "Indirect stakeholders.", "Higher placement rates, a transparent process, accountability."],
  ], { firstColBold: true }),
  spacer(),
  h2("2.3  Functional requirements"),
  p("The last column links each requirement to the code that implements it, so every requirement can be demonstrated in the prototype."),
  table([800, 5200, 3638], ["ID", "Requirement", "Implemented in"], [
    ["FR-01", "A visitor can register as a student or an employer. Email must be unique and the password at least 6 characters.", "`PortalFacade.register`, `auth.register`"],
    ["FR-02", "Users can sign in and out. Deactivated accounts are refused.", "`PortalFacade.authenticate`, `auth.login`"],
    ["FR-03", "A student maintains a profile: university, degree, semester, CGPA, skills, bio, phone and a PDF resume.", "`save_student_profile`, `student.profile`"],
    ["FR-04", "An employer maintains a company profile (name, industry, city, website, about).", "`save_employer_profile`, `employer.company`"],
    ["FR-05", "An admin approves or withdraws an employer. Only approved employers can post, and only their listings are visible.", "`set_employer_approval`, `admin.decide`"],
    ["FR-06", "An employer posts an internship with title, category, description, skills, location, mode, stipend, duration, openings and deadline, with validation.", "`post_internship`, `_validate_internship`"],
    ["FR-07", "An employer edits, closes, reopens or deletes an internship. Deletion is refused when applicants exist.", "`update_internship`, `set_internship_status`, `delete_internship`"],
    ["FR-08", "An admin removes or restores any listing. The employer is notified.", "`set_internship_status`, `admin.internship_status`"],
    ["FR-09", "Anyone can browse open internships and search by keyword.", "`InternshipModel.search`, `public.home`"],
    ["FR-10", "Results can be filtered by category, work mode, city and minimum stipend, and sorted by newest, stipend, deadline or (for students) best skill match.", "`PortalFacade.search`"],
    ["FR-11", "Each listing has a detail page. Students see a skill match percentage computed from their profile.", "`PortalFacade.detail`, `match_score`"],
    ["FR-12", "A student can save internships for later and review the saved list.", "`toggle_saved`, `student.saved`"],
    ["FR-13", "A student applies with a cover letter (at least 40 characters). Only one application per internship; the profile must have a degree and skills; the listing must be open and before its deadline.", "`PortalFacade.apply`"],
    ["FR-14", "A student tracks each application on a progress route and can withdraw it.", "`student.dashboard`, `route` macro"],
    ["FR-15", "An employer lists applicants per internship, filtered by stage, and opens each application (cover letter, profile, resume).", "`employer.applicants`, `employer.application`"],
    ["FR-16", "An employer moves an application through Under review, Shortlisted, Interview, Offer or Reject, with an optional note. Illegal moves are refused.", "`change_application_status`, `ApplicationState`"],
    ["FR-17", "A student accepts or declines an offer. When all openings are filled the internship closes automatically.", "`change_application_status`"],
    ["FR-18", "Each application keeps a time-stamped history of its stages.", "`application_history`, `ApplicationModel.history`"],
    ["FR-19", "Users receive in-app notifications and event e-mails through configurable SMTP; delivery outcomes are recorded in an outbox log.", "`NotificationObserver`, `EmailOutboxObserver`"],
    ["FR-20", "Resumes can only be opened by their owner, an admin, or an employer the student applied to.", "`PortalFacade.resume_path_for`"],
    ["FR-21", "An admin sees overview statistics and an applications-by-stage chart.", "`admin_dashboard`, `admin.overview`"],
    ["FR-22", "An admin activates or deactivates user accounts (not their own).", "`set_user_active`, `admin.user_state`"],
    ["FR-23", "An admin reads an audit log of system events.", "`AuditLogObserver`, `admin.audit`"],
  ], { firstColBold: true }),
  spacer(),
  h2("2.4  Non-functional requirements"),
  table([800, 1700, 3500, 3638], ["ID", "Category", "Requirement", "How the prototype meets it"], [
    ["NFR-01", "Security", "Passwords must never be stored in plain text.", "Hashed with Werkzeug (`generate_password_hash`)."],
    ["NFR-02", "Security", "Forms must resist cross-site request forgery.", "Per-session CSRF token checked on every POST (`check_csrf`)."],
    ["NFR-03", "Security", "Each role may only reach its own pages and data.", "`role_required` decorator, ownership checks in the facade, 403/404 pages."],
    ["NFR-04", "Security", "Uploads must be validated.", "PDF only, 3 MB limit, random file names."],
    ["NFR-05", "Usability", "The interface must be readable on phones and desktops and usable by keyboard.", "Responsive CSS, visible focus rings, skip link, reduced-motion support."],
    ["NFR-06", "Usability", "Errors must say what went wrong and how to fix it.", "Plain-language `PortalError` messages shown as flash notices."],
    ["NFR-07", "Reliability", "Data must stay consistent.", "Foreign keys on, unique (internship, student) constraint, one lock-protected connection."],
    ["NFR-08", "Maintainability", "Responsibilities must be separated and behaviour testable.", "MVC layers, five design patterns, 23 automated tests."],
    ["NFR-09", "Portability", "Must run with minimal set-up.", "Needs only Python and Flask; SQLite file is created and seeded automatically."],
    ["NFR-10", "Auditability", "Important actions must be traceable.", "Every event is written to `audit_log` by an observer."],
    ["NFR-11", "Performance", "Search and dashboards should respond instantly at campus scale.", "Indexed primary keys, single-query listings, pagination limit of 60 results."],
  ], { firstColBold: true }),
  spacer(),
  h2("2.5  Scope and major features"),
  p("**In scope:** accounts and roles; student and company profiles; internship posting and moderation; search, filter, sort and skill matching; applications with a staged hiring process; notifications; an admin console with statistics and an audit log."),
  p("**Out of scope for this prototype:** password reset by e-mail, payments, provider-specific calendar account synchronization and file types other than PDF resumes. SMTP e-mail notifications and downloadable iCalendar invitations are included."),
  p("**Assumptions:** one university tenant; employers are vetted manually by the placement office; deadlines are calendar dates in the server's time zone."),
);

// ---------------- 3 Task 2 (portrait part)
push(
  h1("3  Task 2: UML modelling with PlantUML", true),
  p("All diagrams were written in PlantUML (sources in `docs/uml`). The task list in the brief names three diagrams (use case, class, sequence) while the deliverables table asks for five. We therefore provide **five UML diagrams**: use case, class, sequence, activity and state machine. An entity-relationship diagram of the database is added as supporting material. Class names in the diagrams are the real class names in the code."),
  h2("3.1  Use case diagram"),
  p("Four actors interact with the system. Visitors use the public board. Students, employers and admins each have their own use cases, and all signed-in users receive notifications. The «extend» and «include» relations show optional and mandatory sub-behaviour; for example, applying always includes a complete profile."),
  ...figure(uml("01_use_case.png"), "Use case diagram of the Ladder portal", 560, 800),
  h2("3.2  Class diagram"),
  p("The overview shows the main classes grouped by role: controllers call the **PortalFacade**; the facade creates users through **UserFactory**, asks **ApplicationState** objects to transition, and publishes events on the **EventBus**; observers react through the models; every model reaches storage through the **Database** singleton. Section 5 contains a focused class diagram for each design pattern."),
  ...figure(uml("02_class_diagram.png"), "Class diagram (overview of all layers and patterns)", 640, 790),
);

const body2 = [];   // landscape: sequence diagrams
body2.push(
  h2("3.3  Sequence diagrams"),
  p("Two sequence diagrams show how the components communicate. Diagram 1 follows a student application from the HTTP request to the notification. Diagram 2 shows an employer moving an application, including the failure path when the State object refuses the transition."),
  ...figure(uml("03a_sequence_apply.png"), "Sequence diagram 1: a student applies for an internship", 940, 520),
  ...figure(uml("03b_sequence_review.png"), "Sequence diagram 2: an employer shortlists an application", 940, 430),
);

const body3 = [];   // portrait again
const push3 = (...x) => x.flat().forEach((i) => body3.push(i));
push3(
  h2("3.4  Activity diagrams"),
  p("The activity diagrams use swim-lanes for Employer, Admin, Student and System. The first covers onboarding, approval, posting and applying; the second covers review, interview, offer and the final decision, including automatic closing of a filled internship."),
  ...figure(uml("04a_activity_post_apply.png"), "Activity diagram 1: onboarding, posting and applying", 600, 480),
  ...figure(uml("04b_activity_review.png"), "Activity diagram 2: review to accepted offer", 580, 760),
  h2("3.5  State machine diagram"),
  p("An application is always in exactly one state. Employers drive it forward or reject it; students can withdraw, decline an offer or accept it. Accepted, Rejected and Withdrawn are terminal. This diagram is implemented one-to-one by the State pattern in Section 5.5."),
  ...figure(uml("05_state_application.png"), "State machine of an application", 520, 480),
  h2("3.6  Entity-relationship diagram (supporting)"),
  p("The database has nine tables. A user has either a student or an employer profile; employers own internships; applications link students to internships and have a history; saved internships, notifications and the audit log support the features around them."),
  ...figure(uml("07_er_diagram.png"), "Entity-relationship diagram of the SQLite schema", 580, 460),
);

// ---------------- 4 Task 3
push3(
  h1("4  Task 3: Software architecture", true),
  h2("4.1  Selected architectural style"),
  p("**MVC (Model-View-Controller)**, implemented with Flask. A **facade** and an **event bus** sit between the controllers and the models; they are small service helpers and do not change the style, they keep the controllers thin and decouple side-effects."),
  h2("4.2  Architecture diagram"),
  ...figure(uml("06_architecture.png"), "MVC architecture of Ladder with the numbered request flow", 520, 640),
  h2("4.3  Major components"),
  table([1500, 2300, 5838], ["Layer", "Folder", "Responsibility"], [
    ["Model", "`ladder/models`", "Data and rules. The `Database` singleton, `User` classes and `UserFactory`, the `ApplicationState` classes, and the data-access classes (`UserModel`, `InternshipModel`, `ApplicationModel`, `NotificationModel`, `AuditModel`). No HTML, no HTTP."],
    ["View", "`ladder/views`", "Jinja2 templates, CSS and JavaScript. Templates only display data given to them; reusable macros render tickets, status chips and the progress route."],
    ["Controller", "`ladder/controllers`", "Five Flask blueprints (auth, public, student, employer, admin). Each route reads the request, calls one facade method, flashes errors and chooses the view or redirect. `helpers.py` provides sign-in, role checks and CSRF."],
    ["Services", "`ladder/services`", "`PortalFacade` holds the business workflows. `EventBus` and the observers handle notifications, audit logging, SMTP e-mail delivery and its outbox log."],
  ], { firstColBold: true }),
  spacer(),
  h2("4.4  How the components communicate"),
  ...numbered([
    "The browser sends an HTTP request to a **controller** route.",
    "`helpers.py` checks the session, the user's role and the CSRF token.",
    "The controller calls **one** `PortalFacade` method with plain data (user, ids, form values).",
    "The facade validates input and applies the rules, using the **factory** to build users and **State objects** to judge application moves.",
    "The facade reads and writes through the **model** classes.",
    "The models run SQL through the single **Database** instance.",
    "After a change, the facade **publishes an event** on the `EventBus`.",
    "Observers subscribed to that event write notifications and audit entries, then deliver e-mail through SMTP and record the delivery outcome in the outbox log.",
    "The controller renders a **template** (view) with the result, or redirects with a flash message.",
    "The browser receives the HTML response.",
  ], "flow"),
  h2("4.5  Why MVC was chosen"),
  ...bullets([
    "**Fits the problem:** Ladder is a form-driven, multi-role web application. MVC cleanly separates what users see (views), what they ask for (controllers) and what the business knows (models).",
    "**Three roles, one codebase:** each role gets its own controller and templates while sharing models and rules, so a rule such as \"only approved employers can post\" lives in one place.",
    "**Testability:** because rules live in models and the facade, 23 tests exercise them through the Flask test client without a browser.",
    "**Team work:** three students can work in parallel, one per layer, with few merge conflicts.",
    "**Simplicity:** compared with microservices or event-sourcing, MVC needs no extra infrastructure, which suits a lab prototype and a single university deployment.",
  ]),
  h2("4.6  Advantages and limitations"),
  table([4819, 4819], ["Advantages", "Limitations"], [
    [["Clear separation of concerns.", "Views can change (the UI was redesigned) without touching business rules.", "Easy to test and to explain.", "Well supported by Flask and Jinja2."],
     ["Models and controllers can grow tightly coupled if rules leak into routes (avoided here with the facade).", "A single process and a single SQLite connection limit horizontal scaling.", "Server-rendered pages give fewer instant interactions than a single-page app.", "Cross-cutting features such as notifications need extra structure (the event bus)."]],
  ]),
  spacer(),
  h2("4.7  Architecture reflected in the implementation"),
  p("The brief requires the style to be visible in the actual software. It is, directly in the folder layout: `ladder/models`, `ladder/views`, `ladder/controllers`. Controllers never import SQL or touch tables; they only call the facade. Models never import Flask or render HTML. Templates never query the database. The wiring happens once in `ladder/__init__.py` (`create_app`)."),
);

// ---------------- 5 Task 4
push3(
  h1("5  Task 4: Design pattern implementation", true),
  p("Five patterns are implemented, covering all three required categories. Each is used where it solves a real problem in the portal, not added for show."),
  table([2000, 1600, 3300, 2738], ["Pattern", "Category", "Where it is used", "File"], [
    ["Singleton", "Creational", "One shared database object for the whole application.", "`models/database.py`"],
    ["Factory Method", "Creational", "Creating the right user type (student, employer, admin) from a role name.", "`models/user.py`"],
    ["Facade", "Structural", "One simple interface for all business workflows used by the controllers.", "`services/facade.py`"],
    ["Observer", "Behavioral", "Notifications, audit log and SMTP e-mail delivery react to system events.", "`services/events.py`, `observers.py`"],
    ["State", "Behavioral", "Application life-cycle rules (which moves are legal, and for whom).", "`models/application_state.py`"],
  ], { firstColBold: true }),
  spacer(),
);

function patternBlock(num, name, category, problem, why, where, figFile, figCap, listings) {
  push3(
    h2(`5.${num}  ${name}`),
    table([2200, 7438], null, [
      ["Name and category", `**${name}**, ${category} pattern`],
      ["Problem it addresses", problem],
      ["Why it suits this project", why],
      ["Where and how", where],
    ], { firstColFill: true, firstColBold: true }),
    spacer(80),
    ...figure(uml(figFile), figCap, 560, 380),
  );
  listings.forEach(([label, text]) => push3(p(`**${label}**`, { keepNext: true, after: 60 }), ...code(text)));
}

patternBlock(1, "Singleton", "Creational",
  "Several model classes need the database. Opening a separate connection in each would waste resources, risk locking errors in SQLite and make it hard to switch the database file (for example in tests).",
  "The portal talks to exactly one SQLite file. A single, lock-protected connection is simple, safe, and easy to replace in tests with a temporary file.",
  "`Database` keeps its only instance in a class attribute. `Database.configure(path)` creates it once at start-up in `create_app`; every model then calls `Database.instance()`. An `RLock` protects each query, and the tests call `configure` with a temporary file to get a clean database.",
  "02a_pattern_singleton.png", "Singleton: the Database class and its users",
  [["models/database.py", snip("ladder/models/database.py", "^class Database:", "    def one\\(")],
   ["Use in a model (models/internship.py)", "class InternshipModel:\n    @staticmethod\n    def get(iid):\n        return Database.instance().one(_BASE + \" WHERE i.id = ?\", (iid,))"]]);

patternBlock(2, "Factory Method", "Creational",
  "Three kinds of user share one table but each needs different profile data (a student has a degree and skills, an employer has a company). Without a factory, every caller would need `if role == ...` branches.",
  "Roles are chosen at run time from a form. A factory keeps creation logic in one place, and adding a new role (for example \"alumni\") only needs a new subclass and one `register` line.",
  "`User` is the abstract product with a template method `save()` that inserts the user row and then calls the hook `_save_profile`. `Student`, `Employer` and `Admin` override the hook. `UserFactory.create(role, ...)` looks the role up in a registry and returns the right object. `PortalFacade.register` and the seed script call the factory.",
  "02b_pattern_factory.png", "Factory Method: UserFactory and the User hierarchy",
  [["models/user.py: product and concrete classes", snip("ladder/models/user.py", "^class User:", "^class Employer\\(User\\)")],
   ["models/user.py: the factory", snip("ladder/models/user.py", "^class UserFactory:", "^UserFactory.register\\(\"student\"")],
   ["services/facade.py: the factory in use", "        user = UserFactory.create(role, email=email, name=name, password=password, **extra)\n        uid = user.save()\n        self.bus.publish(\"user_registered\", user_id=uid, role=role, name=extra.get(\"company\") or name)"]]);

patternBlock(3, "Facade", "Structural",
  "Registering, posting or applying touches validation, several models, the State objects and the event bus. If controllers called all of these directly, routes would be long, duplicated and hard to test.",
  "The portal has three user roles with many workflows. A facade gives each controller one task-shaped call, keeps business rules in a single module and hides the subsystems behind it.",
  "`PortalFacade` exposes methods such as `register`, `post_internship`, `search`, `apply`, `change_application_status`, `set_employer_approval` and the three dashboards. Controllers call these and handle only HTTP concerns. Rule violations are raised as `PortalError` and shown as friendly messages by `attempt()`.",
  "02c_pattern_facade.png", "Facade: controllers talk only to PortalFacade",
  [["services/facade.py: one method hides five collaborators", snip("ladder/services/facade.py", "^    def apply\\(", "^    def change_application_status")],
   ["controllers/student.py: the controller stays thin", snip("ladder/controllers/student.py", "^@bp.route\\(\"/apply", "^@bp.route\\(\"/save")]]);

patternBlock(4, "Observer", "Behavioral",
  "When an application is submitted or changes stage, several things must happen: notify people, write an audit entry and send e-mail. Hard-coding these calls inside the business logic would couple it to every side effect.",
  "Notifications are a natural publish/subscribe problem. New reactions (for example SMS) can be added later by writing one observer, without touching the facade.",
  "`EventBus` is the subject with `subscribe`, `unsubscribe` and `publish`. `Observer` is the interface. `NotificationObserver`, `AuditLogObserver` and `EmailOutboxObserver` are the concrete observers, registered in `register_observers`. The mail observer sends configured SMTP messages for application, status, approval and interview events, and logs success or failure to `instance/outbox.log`; without SMTP settings it records that delivery was skipped. The facade publishes events such as `application_submitted` and `application_status_changed`; the audit observer subscribes to `*` and records every event.",
  "02d_pattern_observer.png", "Observer: EventBus and its three observers",
  [["services/events.py: subject and observer interface", snip("ladder/services/events.py", "^class Observer:")],
   ["services/observers.py: a concrete observer", snip("ladder/services/observers.py", "^class NotificationObserver", "^    def _on_user_registered") + "    ...\n" + snip("ladder/services/observers.py", "^    def _on_application_submitted", "^    def _on_application_status_changed")],
   ["services/observers.py: wiring", snip("ladder/services/observers.py", "^def register_observers")],
   ["services/facade.py: publishing an event", "        self.bus.publish(\"application_submitted\", application_id=aid, internship_id=iid, student_id=student[\"id\"],\n                         student_name=student[\"name\"], employer_id=item[\"employer_id\"], title=item[\"title\"])"]]);

patternBlock(5, "State", "Behavioral",
  "An application's allowed actions depend on its stage and on who is acting. A single `if status == ...` block would grow with every rule and be error-prone (for example a student must not shortlist themselves, and nothing may change after acceptance).",
  "The hiring process is a textbook life-cycle. With the State pattern each stage declares its own legal transitions and the roles allowed to trigger them, and the user interface uses the same objects to decide which buttons to show.",
  "`ApplicationState` is the abstract state with `can_transition`, `transition` and `actions_for`. Eight subclasses (`Submitted` ... `Withdrawn`) each hold a `transitions` map. `ApplicationModel` attaches the current state object to each application row; the facade calls `app[\"state\"].transition(target, role)` and receives the next state, or an `IllegalTransition` that becomes a `PortalError`. Templates call `actions_for(role)` to render only the legal buttons.",
  "02e_pattern_state.png", "State: ApplicationState and its eight concrete states",
  [["models/application_state.py: abstract state", snip("ladder/models/application_state.py", "^class IllegalTransition", "^class UnderReview")],
   ["models/application_state.py: a state with two roles", snip("ladder/models/application_state.py", "^class Offered", "^class Accepted")],
   ["services/facade.py: the context delegates to the state", "        try:\n            new_state = app[\"state\"].transition(target, actor[\"role\"])   # <- State pattern\n        except IllegalTransition as exc:\n            raise PortalError(str(exc))\n        ApplicationModel.set_status(aid, app[\"status\"], new_state.name, actor[\"role\"], note)"],
   ["views/templates/student/dashboard.html: the UI asks the state", "{% for target, label in a.state.actions_for('student') %}\n  <form method=\"post\" action=\"{{ url_for('student.act', aid=a.id, target=target) }}\"> ... </form>\n{% endfor %}"]]);

// ---------------- 6 Task 5
push3(
  h1("6  Task 5: Software implementation", true),
  h2("6.1  Technology and acknowledged libraries"),
  table([2600, 7038], ["Library / resource", "Use"], [
    ["Flask 3 (BSD licence)", "Web framework: routing, blueprints, sessions, test client."],
    ["Jinja2 and Werkzeug (bundled with Flask)", "Templating; password hashing and file-name handling."],
    ["SQLite and Python `sqlite3`", "Embedded database."],
    ["Bricolage Grotesque and Instrument Sans (Google Fonts, SIL Open Font Licence)", "Display and body typefaces; the CSS falls back to system fonts when offline."],
    ["PlantUML", "All UML diagrams."],
  ], { firstColBold: true }),
  spacer(),
  h2("6.2  Project structure"),
  ...code(`portal/
  run.py                      start the app (creates and seeds the database on first run)
  requirements.txt            Flask
  ladder/
    __init__.py               create_app(): wires singleton, event bus, facade, blueprints
    seed.py                   demo data (goes through the facade)
    models/                   MODEL
      database.py             Singleton
      user.py                 Factory Method + UserModel
      application_state.py    State pattern
      internship.py           listings, search, skill matching
      application.py          applications, history, notifications, audit
    controllers/              CONTROLLER (Flask blueprints)
      auth.py  public.py  student.py  employer.py  admin.py  helpers.py
    services/
      facade.py               Facade
      events.py  observers.py Observer
    views/                    VIEW
      templates/              Jinja2 (student/, employer/, admin/, partials/)
      static/css/ladder.css   static/js/ladder.js
  tests/test_portal.py        23 automated tests
  docs/uml/*.puml, *.png      PlantUML sources and diagrams
  docs/Ladder_Project_Report.docx`),
  h2("6.3  How to run"),
  ...code(`pip install -r requirements.txt
python run.py                 # open http://127.0.0.1:5000
python -m unittest discover -s tests -v    # run the tests`),
  p("On first launch the database is created and filled with demo data (four companies, six listings, three students and applications at different stages). Deleting `instance/ladder.db` resets the demo."),
  table([2000, 3800, 3838], ["Role", "Email", "Password and notes"], [
    ["Student", "ali@student.test, zara@student.test, maryam@student.test", "ladder123. Maryam has an offer waiting."],
    ["Employer", "hr@northwind.test, talent@brightpay.test, people@clearview.test", "ladder123 (approved companies)."],
    ["Employer (pending)", "jobs@pixelmill.test", "ladder123. Not approved yet, so it cannot post until an admin approves it."],
    ["Admin", "admin@ladder.test", "admin123"],
  ], { firstColBold: true }),
  spacer(),
  h2("6.4  Interface design"),
  p("The visual idea comes from the subject itself. A listing is a **boarding-pass ticket**: the main part describes the role and a perforated stub carries the stipend, the days left and the skill match. An application is a **journey**: a route of stops (Submitted, Under review, Shortlisted, Interview, Offer, Accepted) where reached stops fill in and the current one is ringed in highlighter yellow. Rejected and withdrawn applications end the route in red or grey. The palette is ink navy, cobalt, a cool paper background and a single highlighter accent. Headlines use Bricolage Grotesque; body text uses Instrument Sans. The layout is responsive, keyboard accessible and respects reduced-motion settings."),
  h2("6.5  Prototype walkthrough"),
  p("The screens below were captured from the running prototype with the demo data."),
  ...figure(shot("home.png"), "Public board: search, filters and ticket-style listings", 600, 420),
  ...figure(shot("detail.png"), "Internship detail with the apply panel (signed-out view)", 600, 420),
  ...figure(shot("student.png"), "Student dashboard: applications on the progress route, with offer actions", 600, 420),
  ...figure(shot("postform.png"), "Employer: post an internship", 600, 420),
  ...figure(shot("employer.png"), "Employer dashboard: postings, applicant counts and actions", 600, 420),
  ...figure(shot("applicants.png"), "Employer: applicants for one internship, filtered by stage", 600, 420),
  ...figure(shot("application.png"), "Employer: reviewing one application, with legal actions and history", 600, 420),
  ...figure(shot("admin.png"), "Admin overview: statistics, stage chart and pending approvals", 600, 420),
  ...figure(shot("audit.png"), "Admin audit log written by the audit observer", 600, 420),
);

// mobile pair
{
  const noB = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
  const nb = { top: noB, bottom: noB, left: noB, right: noB };
  const mk = (f) => {
    const { w, h } = pngSize(shot(f)); const k = Math.min(250 / w, 470 / h);
    return new TableCell({ borders: nb, width: { size: 4819, type: WidthType.DXA }, children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new ImageRun({ type: "png", data: fs.readFileSync(shot(f)), transformation: { width: Math.round(w * k), height: Math.round(h * k) },
        altText: { title: f, description: "Mobile screenshot " + f, name: f } })] })] });
  };
  figNo += 1;
  push3(
    new Table({ width: { size: FULL, type: WidthType.DXA }, columnWidths: [4819, 4819], rows: [new TableRow({ cantSplit: true, children: [mk("m_home.png"), mk("m_student.png")] })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 80, after: 200 },
      children: [new TextRun({ text: `Figure ${figNo}: Phone layout (390 px wide): board and student dashboard`, italics: true, size: 19, color: "566086" })] }),
  );
}

push3(
  h2("6.6  Communication between components: a worked trace"),
  p("When Zara clicks **Send application** on a listing, this happens:"),
  ...numbered([
    "`POST /student/apply/5` reaches `student.apply`. `check_csrf` and `role_required(\"student\")` pass.",
    "The controller calls `facade().apply(current_user(), 5, cover_letter)`.",
    "The facade loads the listing via `InternshipModel`, checks it is open, before its deadline, not already applied for, and that the profile is complete.",
    "`ApplicationModel.create` inserts the application (status `submitted`) and its first history row through `Database.instance()`.",
    "The facade publishes `application_submitted`. `NotificationObserver` adds one notification for the employer and one for the student; `AuditLogObserver` writes an audit row; `EmailOutboxObserver` sends application e-mails through SMTP and records each delivery outcome in `instance/outbox.log`.",
    "The controller redirects to the dashboard, which renders the new application on the route at the \"Submitted\" stop.",
  ], "trace"),
  h2("6.7  Testing"),
  p("The suite has **23 automated tests** that drive the real application through the Flask test client against a temporary database. They all pass."),
  table([2700, 1000, 5938], ["Test group", "Tests", "What it checks"], [
    ["Pattern tests", "4", "Singleton returns one instance; the factory builds the right class and rejects unknown roles; State transitions (including illegal moves and terminal states); Observer delivery including the wildcard subscriber."],
    ["Authentication", "5", "Registration, duplicate email, weak password, wrong password, CSRF enforcement, role protection (403 and redirect)."],
    ["Student flow", "5", "Search and filters, apply, duplicate and short-letter rejection, withdraw, access to another student's application, accepting an offer, saving listings, profile and resume access rules."],
    ["Employer flow", "6", "Post, edit, close and delete; validation errors; unapproved employer blocked; delete refused with applicants; the full review pipeline to an accepted offer with six history rows; other employers blocked."],
    ["Admin flow", "3", "Approval unlocks posting; removing listings and deactivating users; every admin page loads; notifications and the audit log."],
  ], { firstColBold: true }),
  spacer(),
  h2("6.8  Consistency of UML, architecture, patterns and code"),
  table([3000, 6638], ["Artefact", "Where it appears in the code"], [
    ["Use case diagram", "Each use case is a route plus a facade method (see the functional requirements table in Section 2.3)."],
    ["Class diagram", "Class and method names are taken from `ladder/models`, `ladder/services` and `ladder/controllers`."],
    ["Sequence diagrams", "Follow `student.apply`, `PortalFacade.apply`, `change_application_status`, `EventBus.publish` and the observers."],
    ["State machine diagram", "Equals the `transitions` maps in `application_state.py` (verified by `test_state_transitions`)."],
    ["Activity diagrams", "Match the workflow enforced by the facade and State classes, including automatic closing of filled internships."],
    ["Architecture diagram", "Matches the folder structure and the 10-step request flow in Section 4.4."],
    ["Design patterns", "Section 5 code listings are extracted directly from the source files."],
  ], { firstColBold: true }),
  spacer(),
);

// ---------------- 7 conclusion
push3(
  h1("7  Conclusion, limitations and future work", true),
  p("Ladder delivers a complete internship workflow for three user roles on an MVC architecture, with five design patterns that each solve a concrete problem: Singleton for the shared database, Factory Method for role-specific users, Facade for business workflows, Observer for notifications and audit, and State for the application life-cycle. The five UML diagrams, the architecture description, the code and the 35 passing tests agree with one another."),
  h3("Limitations"),
  ...bullets([
    "Password reset is not available. SMTP credentials must be configured by the operator; without them, e-mail is marked not sent in the delivery log.",
    "One SQLite connection suits campus-scale use, but a production deployment would move to a server database and a WSGI server.",
    "The student profile stores one PDF resume at a time; a new upload replaces the previous file.",
    "The `Observer` sends SMTP e-mail synchronously inside the request, with a timeout and delivery log; a background queue would improve responsiveness at larger scale.",
  ]),
  h3("Future work"),
  ...bullets([
    "Placement analytics for the admin (time to hire, acceptance rate by company).",
    "Pagination and saved searches on the public board.",
  ]),
  h1("References"),
  ...numbered([
    "Gamma, E., Helm, R., Johnson, R. and Vlissides, J. (1994). *Design Patterns: Elements of Reusable Object-Oriented Software*. Addison-Wesley.",
    "Sommerville, I. (2016). *Software Engineering*, 10th ed. Pearson.",
    "Bass, L., Clements, P. and Kazman, R. (2021). *Software Architecture in Practice*, 4th ed. Addison-Wesley.",
    "Buschmann, F. et al. (1996). *Pattern-Oriented Software Architecture, Volume 1: A System of Patterns*. Wiley.",
    "Pallets Projects. Flask documentation. https://flask.palletsprojects.com/",
    "Pallets Projects. Jinja and Werkzeug documentation. https://jinja.palletsprojects.com/ and https://werkzeug.palletsprojects.com/",
    "SQLite Consortium. SQLite documentation. https://www.sqlite.org/docs.html",
    "PlantUML. Language Reference Guide. https://plantuml.com/guide",
    "Python Software Foundation. `unittest` documentation. https://docs.python.org/3/library/unittest.html",
    "OWASP. Cross-Site Request Forgery Prevention Cheat Sheet. https://cheatsheetseries.owasp.org/",
    "Refactoring Guru. Design Patterns catalogue. https://refactoring.guru/design-patterns",
    "Google Fonts. Bricolage Grotesque and Instrument Sans (SIL Open Font Licence). https://fonts.google.com/",
  ].map((t) => t.replace(/\*/g, "")), "refs"),

  h1("Appendix A  Viva preparation notes", true),
  p("Short answers to questions an examiner is likely to ask. Every member should be able to explain these in their own words."),
  ...[
    ["Which architecture did you use and where is it in the code?", "MVC. Models in `ladder/models`, views in `ladder/views`, controllers in `ladder/controllers`. Controllers call the facade; models never render HTML; templates never query the database."],
    ["Why a facade if you already have MVC?", "Without it, rules like \"approved employers only\" or \"one application per student\" would be copied across controllers. The facade keeps them in one place and keeps controllers to HTTP work."],
    ["How does the State pattern help?", "Each stage class lists its legal next stages and who may trigger them. Adding a stage means adding a class, not editing a long if-chain. The UI also uses `actions_for(role)` so users only see legal buttons."],
    ["What happens if an employer tries to skip from Submitted to Offer?", "`Submitted.transition(\"offered\", \"employer\")` raises `IllegalTransition`; the facade converts it to a `PortalError` and the status is unchanged. `test_state_transitions` covers it."],
    ["Why is Database a Singleton, and what is the downside?", "All models share one lock-protected connection. The downside is global state and harder isolation; we mitigate it with `configure(path)` so tests use a temporary file."],
    ["Where is the Observer pattern and what is its benefit?", "`EventBus` publishes events and three observers subscribe. The facade does not know who reacts, so adding SMS later needs only a new observer."],
    ["How is the factory extensible?", "`UserFactory.register(role, class)` adds a role. The registry replaces `if role ==` branches."],
    ["How do you protect the system?", "Hashed passwords, CSRF tokens on every POST, role checks on each route, ownership checks in the facade, PDF-only uploads with random names, and access rules for resumes."],
    ["Which UML diagrams did you make and why those?", "Use case (what users do), class (structure and patterns), sequence (component communication), activity (workflow) and state machine (application life-cycle), plus an ER diagram for the database."],
    ["What would you improve with more time?", "Placement analytics and a production database."],
  ].flatMap(([q, a]) => [p(`**Q. ${q}**`, { keepNext: true, after: 40, before: 80 }), p(a, { indent: { left: 280 } })]),
);

// ---------- assemble ----------
const A4P = { page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } };
const A4L = { page: { size: { width: 11906, height: 16838, orientation: PageOrientation.LANDSCAPE }, margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } };
const footer = new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [
  new TextRun({ text: "Ladder: Student Career & Internship Portal   |   Page ", size: 18, color: "566086" }),
  new TextRun({ children: [PageNumber.CURRENT], size: 18, color: "566086" })] })] });
const header = new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
  border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: LINE, space: 4 } },
  children: [new TextRun({ text: "Software Design & Architecture Lab, Project, Fall 2026", size: 18, color: "566086" })] })] });

const doc = new Document({
  creator: "SDA Project Group", title: "Ladder: Student Career & Internship Portal, Project Report",
  styles: {
    default: { document: { run: { font: "Calibri", size: 22 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: "Calibri", size: 36, bold: true, color: NAVY }, paragraph: { spacing: { before: 120, after: 200 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: "Calibri", size: 28, bold: true, color: COBALT }, paragraph: { spacing: { before: 280, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: "Calibri", size: 24, bold: true, color: NAVY }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  numbering: { config: [
    { reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
    ...["flow", "trace", "refs"].map((r) => ({ reference: r, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 360 } } } }] })),
  ] },
  sections: [
    { properties: { ...A4P }, children: cover() },
    { properties: { ...A4P }, headers: { default: header }, footers: { default: footer }, children: body1 },
    { properties: { ...A4L }, headers: { default: header }, footers: { default: footer }, children: body2 },
    { properties: { ...A4P }, headers: { default: header }, footers: { default: footer }, children: body3 },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  const out = path.join(ROOT, "docs", "Ladder_Project_Report.docx");
  fs.writeFileSync(out, buf);
  console.log("written", out, buf.length);
});
