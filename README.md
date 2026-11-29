# BRAC Project Management

The real, deployable version of the BRAC Project Management app. It is built from
the prototype in `Project Management v3.1`, but without any of the demo features.

**Built so far (step 1, the foundation):**

- Sign up → confirm the email with a 6-digit code → the Admin approves → sign in
- Forgotten password (a code by email)
- Admin: approve or reject accounts, correct details, deactivate and reactivate
  people, send a password reset code, manage the list of business units, and see
  the audit log
- Projects: start one (you become Owner and PM), the 7 steps, archive and restore
- Teams: PM, Tech, Stakeholder and Sponsor teams, with a head, a deputy and SQA testers
- An activity log for every project

**Coming next:** Questions & facts and the Fact Sheet, then the Proposal & Charter,
the BRD, the SRS, approvals and signing, and SQA / UAT testing.

---

## Run it on your computer

You need Python 3.12. In PowerShell, inside this folder:

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\activate
```

```powershell
pip install -r requirements.txt
```

```powershell
copy .env.example .env
```

Open `.env` and fill in `SECRET_KEY`, `FIRST_ADMIN_EMAIL` and `FIRST_ADMIN_PASSWORD`
(see the comments in the file). Then start the app:

```powershell
uvicorn app.main:app --reload
```

Open http://localhost:8000 and sign in with the Admin email and password from `.env`.

- **No MySQL needed on your computer.** When `DATABASE_URL` is empty, the data goes into a
  small file, `local.db`. Delete that file to start again from nothing.
- **Emails are printed in the terminal** (`EMAIL_METHOD=console`), so you can copy the
  6-digit codes from there.

### Run the tests

```powershell
pytest
```

The tests use their own database (`tests/test.db`), never your `local.db`.

---

## A tour of the code

Start reading at `app/main.py`. Every file begins with a comment saying what it is for.

| File | What it does |
| --- | --- |
| `app/main.py` | Starts the app, connects the pages, handles "not signed in" and "not allowed" |
| `app/settings.py` | Reads every setting from `.env` (or from Render's Environment page) |
| `app/database.py` | The connection to the database |
| `app/models.py` | **The tables**: business units, users, email codes, projects, team members, audit log |
| `app/first_start.py` | Runs at start: creates the tables, the starting business units and the first Admin |
| `app/security.py` | Passwords, signing in and out, and the guards `current_user` / `admin_user` |
| `app/email_codes.py` | The 6-digit codes we email |
| `app/email_sender.py` | Sends email by console, SMTP or Brevo |
| `app/project_rules.py` | **The rules**: the 7 steps, the teams, role names, who may see or change a project |
| `app/audit.py` | Adds a line to the audit log |
| `app/pages.py` | Helpers for showing templates and one-time messages |
| `app/clock.py` | Times are saved in UTC and shown in Dhaka time |
| `app/routes/auth.py` | Pages: sign up, confirm email, sign in, sign out, forgotten password |
| `app/routes/admin.py` | Pages: the Admin's accounts, business units and audit log |
| `app/routes/projects.py` | Pages: projects, overview, team, activity, archive |
| `app/routes/home.py` | Pages: home, and `/health` |
| `app/templates/` | The HTML of every page (Jinja templates). `base.html` is the frame around all of them |
| `app/static/style.css` | The look. Colours are at the top, in `:root` |
| `tests/` | Automatic tests that click through the app |

### How a page works (example: archiving a project)

1. The button in `templates/projects/overview.html` posts a form to `/projects/5/archive`.
2. `archive_project` in `routes/projects.py` receives it. Its parameter `me: Me` makes sure
   someone is signed in (`security.current_user`).
3. It checks the rule (`rules.is_owner`), changes the project, writes to the audit log
   (`record(...)`), and saves (`db.commit()`).
4. It sets a message (`flash(...)`) and sends the browser back to the overview (`go_to(...)`).

Every page in `routes/` follows the same pattern.

### Changing the database tables

Right now the app creates missing tables when it starts, but it **does not change tables
that already exist**. So if you add a column to a class in `models.py`, either delete
`local.db` (on your computer), or wait for the migration tool (Alembic) that will be
added once the tables settle down.

---

## Put it on Render (free plan)

Render's free plan has limits, so the app is set up around them:

| Free-plan limit | What we do |
| --- | --- |
| No outbound SMTP (email) | `EMAIL_METHOD=brevo` sends email over https. On a paid or own server, switch to `smtp`. |
| No MySQL | Use a free MySQL database from another provider and put its address in `DATABASE_URL` |
| No permanent disk | Nothing is saved on the server's disk; everything goes in the database |
| The app sleeps when idle | The first visit after a quiet spell takes about a minute |

Steps:

1. Put this folder in its own GitHub repository.
2. Create a free MySQL database (e.g. Aiven or TiDB Cloud). Its address looks like
   `mysql+pymysql://USER:PASSWORD@HOST:PORT/DATABASE`. Some providers need SSL settings
   added to the end of that address; follow the provider's instructions for PyMySQL.
3. Create a free Brevo account, verify the email address you send from, and create an API key.
4. In Render: **New → Blueprint**, pick the repository. Render reads `render.yaml` and asks for:
   `SITE_URL` (the `https://….onrender.com` address), `DATABASE_URL`, `FIRST_ADMIN_EMAIL`,
   `FIRST_ADMIN_PASSWORD`, `EMAIL_FROM_ADDRESS` and `BREVO_API_KEY`.
5. Open the site and sign in as the Admin.
