# mess-management-system
details about mess 
i want to add it
# Mess Management System

A responsive, browser-based mess administration application built with Python, Flask, SQLite, HTML, CSS and Bootstrap. It is suitable for a college project demonstration and can run on Windows, macOS and Linux.

## Features

- First-run administrator setup and secure password hashing
- Admin and staff roles with protected actions
- Dashboard with student, meal, attendance and payment summaries
- Student registration, search, edit and admin-only delete
- Meal creation and meal-type/date tracking
- Daily attendance with duplicate-entry protection
- Payment records with Cash, UPI, Net Banking and Card modes
- Student-wise attendance and payment reports
- CSV exports for students, attendance and payments
- Responsive interface for desktop, tablet and mobile browsers
- SQLite database created automatically on first run

## Requirements

- Python 3.10 or newer
- A modern browser

PostgreSQL and pgAdmin are **not required** for this version. SQLite keeps setup simple and makes the project easier to run on another computer.

## Run locally

### Windows (PowerShell or Command Prompt)

```bash
py -m venv .venv
.venv\\Scripts\\activate
py -m pip install -r requirements.txt
py app.py
```

### macOS / Linux

```bash
git clone https://github.com/vitthalsalunke/mess-management-system.git
cd mess-management-system
hello
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`. On the first visit, the app redirects to `/setup` so you can create the administrator account. Use a strong password.

## Create a staff account

Sign in as the administrator, then open **Staff Accounts** from the sidebar. Staff can manage day-to-day records; destructive actions and staff account management are administrator-only.

## Database and backup

The default database is `mess.db` in the project directory. Stop the app and copy this file to create a backup. Do not commit the database or real student information to GitHub.

To use another database file, set `DATABASE_PATH` in your environment.

## Deploy

The included `Procfile` runs Gunicorn on hosting platforms that support Python web services. Set these environment variables in your hosting dashboard:

- `SECRET_KEY`: a long, random secret (never publish it)
- `DATABASE_PATH`: a persistent writable path if your host provides one

For a production deployment, use a persistent disk for SQLite or migrate to a managed database. Do not use Flask's development server in production.

## GitHub upload

1. Create a new **private** GitHub repository first if your project contains real personal/student data.
2. Add the project files, but do not upload `.env`, `mess.db`, passwords, or real student records.
3. Commit and push:

```bash
git init
git add .
git commit -m "Build responsive Mess Management System"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/mess-management-system.git
git push -u origin main
```

## Important notes

- The first administrator is created through the one-time setup page; setup is disabled after the first account exists.
- Change `SECRET_KEY` before deployment.
- This is an academic management project, not a certified accounting or payment gateway. Payment entries are manual records; the app does not process UPI/card transactions.
- Use fictional/sample data for public demonstrations.
