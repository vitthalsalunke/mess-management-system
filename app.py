import os
import csv
import io
import sqlite3
from datetime import date, datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort, make_response
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_wtf.csrf import CSRFProtect

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "mess.db"))

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "change-this-secret-before-deployment"),
    WTF_CSRF_TIME_LIMIT=None,
)
csrf = CSRFProtect(app)

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin','staff')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS students(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            enrollment_no TEXT NOT NULL UNIQUE,
            email TEXT,
            phone TEXT,
            course TEXT,
            academic_year TEXT,
            status TEXT NOT NULL DEFAULT 'Active' CHECK(status IN ('Active','Inactive')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS meals(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            meal_type TEXT NOT NULL CHECK(meal_type IN ('Breakfast','Lunch','Dinner')),
            price REAL NOT NULL CHECK(price >= 0),
            meal_date TEXT NOT NULL,
            description TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS attendance(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            meal_id INTEGER REFERENCES meals(id) ON DELETE SET NULL,
            attendance_date TEXT NOT NULL,
            meal_type TEXT NOT NULL CHECK(meal_type IN ('Breakfast','Lunch','Dinner')),
            status TEXT NOT NULL CHECK(status IN ('Present','Absent')),
            UNIQUE(student_id, attendance_date, meal_type)
        );
        CREATE TABLE IF NOT EXISTS payments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
            amount REAL NOT NULL CHECK(amount > 0),
            payment_date TEXT NOT NULL,
            mode TEXT NOT NULL CHECK(mode IN ('Cash','UPI','Net Banking','Card')),
            reference TEXT DEFAULT '',
            note TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(attendance_date);
        CREATE INDEX IF NOT EXISTS idx_payments_date ON payments(payment_date);
        """)
init_db()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapped

def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapped(*args, **kwargs):
        if session.get("role") != "admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapped

@app.context_processor
def inject_globals():
    return {"today": date.today().isoformat(), "current_year": date.today().year}

@app.route("/setup", methods=["GET", "POST"])
def setup():
    with get_db() as db:
        count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count:
        return redirect(url_for("login"))
    if request.method == "POST":
        name = request.form.get("full_name","").strip()
        username = request.form.get("username","").strip().lower()
        password = request.form.get("password","")
        confirm = request.form.get("confirm_password","")
        if not name or not username or len(password) < 8 or password != confirm:
            flash("Enter all details. Password must be at least 8 characters and both passwords must match.", "danger")
        else:
            with get_db() as db:
                db.execute("INSERT INTO users(full_name,username,password_hash,role) VALUES(?,?,?,'admin')",
                           (name, username, generate_password_hash(password)))
            flash("Administrator created. Please sign in.", "success")
            return redirect(url_for("login"))
    return render_template("setup.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username","").strip().lower()
        password = request.form.get("password","")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.update(user_id=user["id"], full_name=user["full_name"], role=user["role"])
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")

@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("login"))

@app.route("/")
def index():
    return redirect(url_for("dashboard") if session.get("user_id") else url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    with get_db() as db:
        stats = {
            "students": db.execute("SELECT COUNT(*) FROM students WHERE status='Active'").fetchone()[0],
            "meals": db.execute("SELECT COUNT(*) FROM meals").fetchone()[0],
            "present": db.execute("SELECT COUNT(*) FROM attendance WHERE attendance_date=? AND status='Present'", (date.today().isoformat(),)).fetchone()[0],
            "revenue": db.execute("SELECT COALESCE(SUM(amount),0) FROM payments").fetchone()[0],
        }
        recent_payments = db.execute("""SELECT p.*,s.name student_name,s.enrollment_no FROM payments p
                                      JOIN students s ON s.id=p.student_id ORDER BY p.id DESC LIMIT 6""").fetchall()
        meal_counts = db.execute("""SELECT meal_type, COUNT(*) total FROM attendance
                                  WHERE attendance_date=? AND status='Present' GROUP BY meal_type""", (date.today().isoformat(),)).fetchall()
    return render_template("dashboard.html", stats=stats, recent_payments=recent_payments, meal_counts=meal_counts)

@app.route("/students", methods=["GET","POST"])
@login_required
def students():
    if request.method == "POST":
        f=request.form
        try:
            with get_db() as db:
                db.execute("""INSERT INTO students(name,enrollment_no,email,phone,course,academic_year,status)
                VALUES(?,?,?,?,?,?,?)""", (f["name"].strip(),f["enrollment_no"].strip(),f.get("email","").strip(),
                f.get("phone","").strip(),f.get("course","").strip(),f.get("academic_year","").strip(),f.get("status","Active")))
            flash("Student added successfully.", "success")
        except sqlite3.IntegrityError:
            flash("Enrollment number already exists or the submitted details are invalid.", "danger")
        return redirect(url_for("students"))
    q=request.args.get("q","").strip()
    with get_db() as db:
        rows=db.execute("""SELECT s.*, COALESCE((SELECT SUM(amount) FROM payments p WHERE p.student_id=s.id),0) paid
        FROM students s WHERE s.name LIKE ? OR s.enrollment_no LIKE ? ORDER BY s.name""",(f"%{q}%",f"%{q}%")).fetchall()
    return render_template("students.html", rows=rows, q=q)

@app.route("/students/<int:student_id>/edit", methods=["GET","POST"])
@login_required
def edit_student(student_id):
    with get_db() as db:
        student=db.execute("SELECT * FROM students WHERE id=?",(student_id,)).fetchone()
        if not student: abort(404)
        if request.method=="POST":
            f=request.form
            try:
                db.execute("""UPDATE students SET name=?,enrollment_no=?,email=?,phone=?,course=?,academic_year=?,status=? WHERE id=?""",
                (f["name"].strip(),f["enrollment_no"].strip(),f.get("email","").strip(),f.get("phone","").strip(),
                 f.get("course","").strip(),f.get("academic_year","").strip(),f["status"],student_id))
                flash("Student details updated.", "success")
                return redirect(url_for("students"))
            except sqlite3.IntegrityError:
                flash("Enrollment number is already in use.", "danger")
    return render_template("student_edit.html", student=student)

@app.post("/students/<int:student_id>/delete")
@admin_required
def delete_student(student_id):
    with get_db() as db: db.execute("DELETE FROM students WHERE id=?",(student_id,))
    flash("Student and linked records deleted.", "success")
    return redirect(url_for("students"))

@app.route("/meals", methods=["GET","POST"])
@login_required
def meals():
    if request.method=="POST":
        f=request.form
        try:
            price=float(f["price"])
            if price < 0: raise ValueError()
            with get_db() as db:
                db.execute("INSERT INTO meals(name,meal_type,price,meal_date,description) VALUES(?,?,?,?,?)",
                           (f["name"].strip(),f["meal_type"],price,f["meal_date"],f.get("description","").strip()))
            flash("Meal added successfully.", "success")
        except (ValueError, KeyError, sqlite3.IntegrityError):
            flash("Please enter valid meal details and a non-negative price.", "danger")
        return redirect(url_for("meals"))
    with get_db() as db:
        rows=db.execute("SELECT * FROM meals ORDER BY meal_date DESC,id DESC").fetchall()
    return render_template("meals.html", rows=rows)

@app.post("/meals/<int:meal_id>/delete")
@admin_required
def delete_meal(meal_id):
    with get_db() as db: db.execute("DELETE FROM meals WHERE id=?",(meal_id,))
    flash("Meal deleted. Existing attendance is retained.", "success")
    return redirect(url_for("meals"))

@app.route("/attendance", methods=["GET","POST"])
@login_required
def attendance():
    if request.method=="POST":
        f=request.form
        try:
            with get_db() as db:
                db.execute("""INSERT INTO attendance(student_id,meal_id,attendance_date,meal_type,status)
                VALUES(?,?,?,?,?)""",(int(f["student_id"]),int(f["meal_id"]) if f.get("meal_id") else None,
                f["attendance_date"],f["meal_type"],f["status"]))
            flash("Attendance saved.", "success")
        except (sqlite3.IntegrityError, ValueError):
            flash("Attendance could not be saved. Check the student, meal and duplicate entry.", "danger")
        return redirect(url_for("attendance"))
    q=request.args.get("date",date.today().isoformat())
    with get_db() as db:
        students=db.execute("SELECT id,name,enrollment_no FROM students WHERE status='Active' ORDER BY name").fetchall()
        meals=db.execute("SELECT id,name,meal_type,meal_date FROM meals ORDER BY meal_date DESC").fetchall()
        rows=db.execute("""SELECT a.*,s.name student_name,s.enrollment_no FROM attendance a JOIN students s ON s.id=a.student_id
                         WHERE a.attendance_date=? ORDER BY a.id DESC""",(q,)).fetchall()
    return render_template("attendance.html", students=students, meals=meals, rows=rows, selected_date=q)

@app.post("/attendance/<int:attendance_id>/delete")
@admin_required
def delete_attendance(attendance_id):
    with get_db() as db: db.execute("DELETE FROM attendance WHERE id=?",(attendance_id,))
    flash("Attendance entry deleted.", "success")
    return redirect(url_for("attendance"))

@app.route("/payments", methods=["GET","POST"])
@login_required
def payments():
    if request.method=="POST":
        f=request.form
        try:
            amount=float(f["amount"])
            if amount <= 0: raise ValueError()
            with get_db() as db:
                db.execute("""INSERT INTO payments(student_id,amount,payment_date,mode,reference,note)
                VALUES(?,?,?,?,?,?)""",(int(f["student_id"]),amount,f["payment_date"],f["mode"],
                f.get("reference","").strip(),f.get("note","").strip()))
            flash("Payment recorded successfully.", "success")
        except (ValueError, sqlite3.IntegrityError, KeyError):
            flash("Please check the payment details. Amount must be greater than zero.", "danger")
        return redirect(url_for("payments"))
    with get_db() as db:
        students=db.execute("SELECT id,name,enrollment_no FROM students WHERE status='Active' ORDER BY name").fetchall()
        rows=db.execute("""SELECT p.*,s.name student_name,s.enrollment_no FROM payments p JOIN students s ON s.id=p.student_id
                         ORDER BY p.payment_date DESC,p.id DESC""").fetchall()
        total=db.execute("SELECT COALESCE(SUM(amount),0) FROM payments").fetchone()[0]
    return render_template("payments.html", students=students, rows=rows, total=total)

@app.post("/payments/<int:payment_id>/delete")
@admin_required
def delete_payment(payment_id):
    with get_db() as db: db.execute("DELETE FROM payments WHERE id=?",(payment_id,))
    flash("Payment record deleted.", "success")
    return redirect(url_for("payments"))

@app.route("/reports")
@login_required
def reports():
    with get_db() as db:
        summary=db.execute("""SELECT s.id,s.name,s.enrollment_no,
        (SELECT COUNT(*) FROM attendance a WHERE a.student_id=s.id AND a.status='Present') present,
        (SELECT COUNT(*) FROM attendance a WHERE a.student_id=s.id AND a.status='Absent') absent,
        (SELECT COALESCE(SUM(p.amount),0) FROM payments p WHERE p.student_id=s.id) paid
        FROM students s ORDER BY s.name""").fetchall()
        total=db.execute("SELECT COALESCE(SUM(amount),0) FROM payments").fetchone()[0]
        attendance_total=db.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
    return render_template("reports.html", summary=summary,total=total,attendance_total=attendance_total)

@app.route("/export/<kind>.csv")
@login_required
def export_csv(kind):
    queries={
      "students":("SELECT name,enrollment_no,email,phone,course,academic_year,status FROM students ORDER BY name",
                  ["Name","Enrollment No","Email","Phone","Course","Academic Year","Status"]),
      "attendance":("""SELECT s.name,s.enrollment_no,a.attendance_date,a.meal_type,a.status FROM attendance a
                     JOIN students s ON s.id=a.student_id ORDER BY a.attendance_date DESC""",
                    ["Student","Enrollment No","Date","Meal","Status"]),
      "payments":("""SELECT s.name,s.enrollment_no,p.amount,p.payment_date,p.mode,p.reference FROM payments p
                   JOIN students s ON s.id=p.student_id ORDER BY p.payment_date DESC""",
                  ["Student","Enrollment No","Amount","Date","Mode","Reference"])
    }
    if kind not in queries: abort(404)
    sql,headers=queries[kind]
    with get_db() as db: rows=db.execute(sql).fetchall()
    output=io.StringIO()
    writer=csv.writer(output); writer.writerow(headers)
    writer.writerows([tuple(row) for row in rows])
    response=make_response("\\ufeff"+output.getvalue())
    response.headers["Content-Type"]="text/csv; charset=utf-8"
    response.headers["Content-Disposition"]=f"attachment; filename=mess_{kind}_{date.today().isoformat()}.csv"
    return response

@app.route("/staff", methods=["GET","POST"])
@admin_required
def staff():
    if request.method=="POST":
        f=request.form
        if len(f.get("password","")) < 8:
            flash("Staff password must contain at least 8 characters.", "danger")
        else:
            try:
                with get_db() as db:
                    db.execute("INSERT INTO users(full_name,username,password_hash,role) VALUES(?,?,?,'staff')",
                    (f["full_name"].strip(),f["username"].strip().lower(),generate_password_hash(f["password"])))
                flash("Staff account created.", "success")
            except sqlite3.IntegrityError: flash("That username already exists.", "danger")
        return redirect(url_for("staff"))
    with get_db() as db: users=db.execute("SELECT id,full_name,username,role,created_at FROM users ORDER BY id").fetchall()
    return render_template("staff.html", users=users)

@app.post("/staff/<int:user_id>/delete")
@admin_required
def delete_staff(user_id):
    if user_id == session.get("user_id"):
        flash("You cannot delete your own account while signed in.", "danger")
    else:
        with get_db() as db:
            user=db.execute("SELECT role FROM users WHERE id=?",(user_id,)).fetchone()
            if user and user["role"]=="staff": db.execute("DELETE FROM users WHERE id=?",(user_id,))
            else: flash("Administrator accounts cannot be deleted here.", "danger")
        flash("Staff account deleted.", "success")
    return redirect(url_for("staff"))

@app.errorhandler(403)
def forbidden(error): return render_template("error.html", code=403, message="You do not have permission to access this page."),403
@app.errorhandler(404)
def not_found(error): return render_template("error.html", code=404, message="The page or record you requested was not found."),404

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT",5000)), debug=os.environ.get("FLASK_DEBUG")=="1")
