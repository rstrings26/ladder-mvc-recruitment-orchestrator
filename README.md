# Ladder: Student Career & Internship Portal

SDA Lab project (Fall 2026, topic 15). Flask + SQLite, MVC architecture, five design patterns.

## Run
```
pip install -r requirements.txt
python run.py            # http://127.0.0.1:5000  (database is created and seeded on first run)
python -m unittest discover -s tests -v
```
Delete `instance/ladder.db` to reset the demo data.

## E-mail notifications

The portal sends e-mail for applications, application status changes, employer approval, listing changes, account activation changes, and interview scheduling. Configure an SMTP server in the same terminal before starting Flask:

```powershell
$env:LADDER_SMTP_HOST = "smtp.example.com"
$env:LADDER_SMTP_PORT = "587"
$env:LADDER_SMTP_USERNAME = "your-smtp-user"
$env:LADDER_SMTP_PASSWORD = "your-smtp-password"
$env:LADDER_SMTP_FROM = "portal@example.com"
$env:LADDER_SMTP_USE_TLS = "true"
python run.py
```

Use the credentials and sender address supplied by your mail provider. SMTP is optional during local development: without `LADDER_SMTP_HOST` and `LADDER_SMTP_FROM`, messages are marked as not sent in `instance/outbox.log`. Successful and failed deliveries are also recorded there; a mail server outage does not block portal actions.

## Demo accounts
| Role | Email | Password |
|---|---|---|
| Student | ali@student.test, zara@student.test, maryam@student.test | ladder123 |
| Employer | hr@northwind.test, talent@brightpay.test, people@clearview.test | ladder123 |
| Employer (pending approval) | jobs@pixelmill.test | ladder123 |
| Admin | admin@ladder.test | admin123 |

## Layout
- `ladder/models` Model: Singleton (`database.py`), Factory Method (`user.py`), State (`application_state.py`)
- `ladder/views` View: Jinja templates, CSS, JS
- `ladder/controllers` Controller: Flask blueprints
- `ladder/services` Facade (`facade.py`), Observer (`events.py`, `observers.py`)
- `docs/uml` PlantUML sources and PNGs; `docs/Ladder_Project_Report.docx` the report
- `docs/build_report.js` regenerates the report from the source files

## Deploy on Railway

The `Dockerfile` is all Railway needs. From this `portal` folder:

```powershell
railway login
railway init
railway up
```

Then, in the Railway dashboard, open the service and:

1. **Variables**: add `LADDER_SECRET` (a long random string) and `LADDER_ADMIN_PASSWORD`. The app will not start without them.
2. **Volume**: attach one to the service with mount path `/data`. The database, resumes and outbox log are stored there and survive redeploys.
3. **Networking**: click *Generate Domain* to get the public link.

Keep one replica and one worker (SQLite). Railway blocks SMTP below the Pro plan, so leave the `LADDER_SMTP_*` variables unset there; in-app notifications still work. The demo student and employer accounts keep the public password `ladder123`.
