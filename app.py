
import os
import io
import secrets
from datetime import datetime
from functools import wraps
from contextlib import contextmanager

import psycopg2
from psycopg2.extras import RealDictCursor

from flask import (
    Flask, request, redirect, url_for, session,
    send_file, render_template, abort, flash
)

from werkzeug.security import check_password_hash, generate_password_hash

import qrcode

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader


# ---------------- CONFIGURATION ----------------

app = Flask(__name__)

app.secret_key = os.environ.get("SECRET_KEY")

DATABASE_URL = os.environ.get("DATABASE_URL")

if not app.secret_key:
    raise RuntimeError("SECRET_KEY is missing in Render.")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing in Render.")

SCHOOL = "Government Boys Middle School Walanwar"
ZONE = "Baramulla, Jammu and Kashmir"
UDISE = "01020201601"


# ---------------- DATABASE CONNECTION ----------------

@contextmanager
def db():
    conn = psycopg2.connect(DATABASE_URL)

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ---------------- DATABASE INITIALIZATION ----------------

def init_db():

    with db() as con:

        con.execute("""
            CREATE TABLE IF NOT EXISTS certificates (
                id BIGSERIAL PRIMARY KEY,
                cert_no TEXT UNIQUE NOT NULL,
                token TEXT UNIQUE NOT NULL,
                cert_type TEXT NOT NULL,
                student_name TEXT NOT NULL,
                father_name TEXT NOT NULL,
                class_name TEXT NOT NULL,
                session_name TEXT NOT NULL,
                issue_date TEXT NOT NULL,
                details TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'VALID',
                created_at TEXT NOT NULL
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL
            )
        """)

        username = os.environ.get("ADMIN_USERNAME", "schooladmin")
        password = os.environ.get("ADMIN_PASSWORD")

        con.execute(
            "SELECT username FROM admins WHERE username = %s",
            (username,)
        )

        existing = con.fetchone()

        if not existing and password:

            con.execute("""
                INSERT INTO admins (username, password_hash)
                VALUES (%s, %s)
            """, (
                username,
                generate_password_hash(password)
            ))


init_db()


# ---------------- ADMIN AUTHENTICATION ----------------

def admin_required(fn):

    @wraps(fn)
    def wrapped(*args, **kwargs):

        if not session.get("admin"):
            return redirect(url_for("login"))

        return fn(*args, **kwargs)

    return wrapped


# ---------------- HOME ----------------

@app.route("/")
def home():

    return render_template(
        "home.html",
        school=SCHOOL,
        zone=ZONE,
        udise=UDISE
    )


# ---------------- LOGIN ----------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        with db() as con:

            con.execute(
                "SELECT * FROM admins WHERE username = %s",
                (username,)
            )

            admin = con.fetchone()

        if admin and check_password_hash(
            admin["password_hash"], password
        ):

            session.clear()
            session["admin"] = username

            return redirect(url_for("dashboard"))

        flash("Invalid username or password.")

    return render_template("login.html")


# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("home"))


# ---------------- ADMIN DASHBOARD ----------------

@app.route("/admin")
@admin_required
def dashboard():

    with db() as con:

        con.execute("""
            SELECT * FROM certificates
            ORDER BY id DESC
            LIMIT 200
        """)

        rows = con.fetchall()

    return render_template("dashboard.html", rows=rows)


# ---------------- ISSUE CERTIFICATE ----------------


@app.route("/admin/issue", methods=["GET", "POST"])
@admin_required
def issue():

    if request.method == "POST":

        cert_no = request.form.get("cert_no", "").strip().upper()
        cert_type = request.form.get("cert_type", "").strip()
        student = request.form.get("student_name", "").strip()
        father = request.form.get("father_name", "").strip()
        class_name = request.form.get("class_name", "").strip()
        session_name = request.form.get("session_name", "").strip()
        issue_date = request.form.get("issue_date", "").strip()
        details = request.form.get("details", "").strip()

        if not all([
            cert_no, cert_type, student, father,
            class_name, session_name, issue_date
        ]):
            flash("Please complete all required fields.")
            return render_template("issue.html")

        try:
            datetime.strptime(issue_date, "%Y-%m-%d")
        except ValueError:
            flash("Invalid issue date.")
            return render_template("issue.html")

        token = secrets.token_urlsafe(24)

        try:
            with db() as con:

                con.execute(
                    "SELECT id FROM certificates WHERE cert_no = %s",
                    (cert_no,)
                )

                if con.fetchone():
                    flash("This certificate number already exists.")
                    return render_template("issue.html")

                con.execute("""
                    INSERT INTO certificates (
                        cert_no, token, cert_type, student_name,
                        father_name, class_name, session_name,
                        issue_date, details, status, created_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, 'VALID', %s
                    )
                """, (
                    cert_no, token, cert_type, student,
                    father, class_name, session_name,
                    issue_date, details,
                    datetime.utcnow().isoformat()
                ))

        except psycopg2.errors.UniqueViolation:
            flash("This certificate number already exists.")
            return render_template("issue.html")

        return redirect(url_for("certificate_pdf", token=token))

    return render_template("issue.html")

def issue():
    cert_no = ""

    if request.method == "POST":

        cert_type = request.form.get("cert_type", "").strip()
        student = request.form.get("student_name", "").strip()
        father = request.form.get("father_name", "").strip()
        class_name = request.form.get("class_name", "").strip()
        session_name = request.form.get("session_name", "").strip()
        issue_date = request.form.get("issue_date", "").strip()
        details = request.form.get("details", "").strip()

        if not all([
            cert_type,
            student,
            father,
            class_name,
            session_name,
            issue_date
        ]):

            flash("Please complete all required fields.")

            return render_template("issue.html")

        try:
            year = datetime.strptime(
                issue_date, "%Y-%m-%d"
            ).year

        except ValueError:

            flash("Invalid issue date.")

            return render_template("issue.html")

        prefix = {
            "Bonafide Certificate": "BON",
            "Marks Card": "MRK",
            "School Leaving Certificate": "SLC"
        }.get(cert_type, "SCH")

        token = secrets.token_urlsafe(24)

        with db() as con:

            # Prevent duplicate certificate numbers
            # when multiple requests arrive together.
            con.execute("""
                LOCK TABLE certificates
                IN EXCLUSIVE MODE
            """)

            con.execute("""
                SELECT COUNT(*) AS total
                FROM certificates
                WHERE cert_no LIKE %s
            """, (f"GBMSW/{prefix}/{year}/%",))

            count = con.fetchone()["total"] + 1

            cert_no = (
                f"GBMSW/{prefix}/{year}/{count:04d}"
            )

            con.execute("""
                INSERT INTO certificates (
                    cert_no,
                    token,
                    cert_type,
                    student_name,
                    father_name,
                    class_name,
                    session_name,
                    issue_date,
                    details,
                    status,
                    created_at
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, 'VALID', %s
                )
            """, (
                cert_no,
                token,
                cert_type,
                student,
                father,
                class_name,
                session_name,
                issue_date,
                details,
                datetime.utcnow().isoformat()
            ))

        return redirect(
            url_for("certificate_pdf", token=token)
        )

    return render_template("issue.html")


# ---------------- REVOKE CERTIFICATE ----------------

@app.route("/admin/revoke/<int:cert_id>", methods=["POST"])
@admin_required
def revoke(cert_id):

    with db() as con:

        con.execute("""
            UPDATE certificates
            SET status = 'REVOKED'
            WHERE id = %s
        """, (cert_id,))

    flash("Certificate status updated.")

    return redirect(url_for("dashboard"))


# ---------------- VERIFY CERTIFICATE ----------------

@app.route("/verify/<token>")
def verify(token):

    with db() as con:

        con.execute("""
            SELECT * FROM certificates
            WHERE token = %s
        """, (token,))

        cert = con.fetchone()

    if not cert:

        return render_template(
            "verify.html",
            cert=None
        )

    return render_template(
        "verify.html",
        cert=cert
    )


# ---------------- DOWNLOAD CERTIFICATE PDF ----------------

@app.route("/certificate/<token>.pdf")
@admin_required
def certificate_pdf(token):

    with db() as con:

        con.execute("""
            SELECT * FROM certificates
            WHERE token = %s
        """, (token,))

        cert = con.fetchone()

    if not cert:
        abort(404)

    verify_url = (
        request.url_root.rstrip("/")
        + url_for("verify", token=token)
    )

    qr = qrcode.make(verify_url)

    qr_buf = io.BytesIO()
    qr.save(qr_buf, format="PNG")
    qr_buf.seek(0)

    out = io.BytesIO()

    c = canvas.Canvas(out, pagesize=A4)

    w, h = A4

    c.setStrokeColor(colors.HexColor("#183b65"))
    c.setLineWidth(2)

    c.rect(
        13 * mm,
        13 * mm,
        w - 26 * mm,
        h - 26 * mm
    )

    c.setFillColor(colors.HexColor("#183b65"))
    c.setFont("Helvetica-Bold", 18)

    c.drawCentredString(
        w / 2,
        h - 35 * mm,
        SCHOOL
    )

    c.setFont("Helvetica", 10)

    c.drawCentredString(
        w / 2,
        h - 43 * mm,
        f"{ZONE} | UDISE: {UDISE}"
    )

    c.setStrokeColor(colors.HexColor("#9aa9b8"))

    c.line(
        25 * mm,
        h - 49 * mm,
        w - 25 * mm,
        h - 49 * mm
    )

    c.setFillColor(colors.HexColor("#172554"))
    c.setFont("Helvetica-Bold", 23)

    c.drawCentredString(
        w / 2,
        h - 70 * mm,
        cert["cert_type"].upper()
    )

    c.setFillColor(colors.black)
    c.setFont("Helvetica", 12)

    c.drawCentredString(
        w / 2,
        h - 91 * mm,
        "This is to certify that"
    )

    c.setFont("Helvetica-Bold", 19)

    c.drawCentredString(
        w / 2,
        h - 108 * mm,
        cert["student_name"]
    )

    c.setFont("Helvetica", 12)

    lines = [
        f"Father's Name: {cert['father_name']}",
        f"Class: {cert['class_name']}     Academic Session: {cert['session_name']}",
        f"Certificate Number: {cert['cert_no']}",
        f"Date of Issue: {cert['issue_date']}",
    ]

    y = h - 127 * mm

    for line in lines:

        c.drawCentredString(w / 2, y, line)

        y -= 10 * mm

    if cert["details"]:

        c.setFont("Helvetica", 10)

        for line in cert["details"].splitlines()[:4]:

            c.drawCentredString(
                w / 2,
                y - 2 * mm,
                line[:110]
            )

            y -= 7 * mm

    c.drawImage(
        ImageReader(qr_buf),
        w / 2 - 18 * mm,
        34 * mm,
        36 * mm,
        36 * mm
    )

    c.setFont("Helvetica", 8)

    c.drawCentredString(
        w / 2,
        28 * mm,
        "Scan to verify this certificate online"
    )

    c.setFont("Helvetica", 10)

    c.drawString(
        25 * mm,
        25 * mm,
        "Head of Institution"
    )

    c.drawRightString(
        w - 25 * mm,
        25 * mm,
        "Official Seal"
    )

    c.showPage()
    c.save()

    out.seek(0)

    filename = cert["cert_no"].replace("/", "_") + ".pdf"

    return send_file(
        out,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename
    )


# ---------------- APPLICATION START ----------------

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
