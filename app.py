from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory, Response
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from pypdf import PdfReader
from PIL import Image
import pytesseract
import mimetypess
import pymysql
import os
import uuid
import csv
import io
from ai_engine import screen_resume

app = Flask(__name__)
app.secret_key = "talentlens-secret-change-later"
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # max 5 MB

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}

# Tell Python where Tesseract (the OCR tool) is installed on Windows
TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.path.exists(TESSERACT_PATH):
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH


def get_db():
    return pymysql.connect(
        host="localhost",
        user="root",
        password="",
        database="talentlens",
        cursorclass=pymysql.cursors.DictCursor
    )


@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


# ---------------- MODULE 1: LOGIN & REGISTER ----------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        role = request.form["role"]

        if not name or not email or len(password) < 6 or role not in ("recruiter", "candidate"):
            flash("Please fill all fields. Password must be at least 6 characters.", "danger")
            return render_template("register.html")

        conn = get_db()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM users WHERE email = %s", (email,))
                if cur.fetchone():
                    flash("This email is already registered. Please log in.", "warning")
                    return redirect(url_for("login"))
                cur.execute(
                    "INSERT INTO users (name, email, password_hash, role) VALUES (%s, %s, %s, %s)",
                    (name, email, generate_password_hash(password), role)
                )
            conn.commit()
        finally:
            conn.close()

        flash("Account created! Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        conn = get_db()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM users WHERE email = %s", (email,))
                user = cur.fetchone()
        finally:
            conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            return redirect(url_for("dashboard"))

        flash("Wrong email or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.", "info")
    return redirect(url_for("login"))


# ---------------- DASHBOARD (MODULE 7 adds recruiter stats) ----------------

@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    open_jobs = []
    stats = {}
    job_stats = []

    conn = get_db()
    try:
        with conn.cursor() as cur:
            if session["role"] == "candidate":
                cur.execute(
                    "SELECT j.*, u.name AS recruiter_name FROM jobs j "
                    "JOIN users u ON u.id = j.recruiter_id "
                    "WHERE j.status = 'open' ORDER BY j.created_at DESC"
                )
                open_jobs = cur.fetchall()
            else:
                # Totals for the number cards
                cur.execute(
                    "SELECT COUNT(*) AS total_jobs, SUM(status = 'open') AS open_jobs "
                    "FROM jobs WHERE recruiter_id = %s",
                    (session["user_id"],)
                )
                job_totals = cur.fetchone()

                cur.execute(
                    "SELECT COUNT(*) AS total_apps, "
                    "SUM(a.status = 'pending') AS pending, "
                    "SUM(a.status = 'screened') AS screened, "
                    "SUM(a.status = 'shortlisted') AS shortlisted, "
                    "SUM(a.status = 'rejected') AS rejected, "
                    "ROUND(AVG(a.score)) AS avg_score "
                    "FROM applications a JOIN jobs j ON j.id = a.job_id WHERE j.recruiter_id = %s",
                    (session["user_id"],)
                )
                app_totals = cur.fetchone()

                # Empty totals come back as None, so turn them into 0
                stats = {k: int(v or 0) for k, v in {**job_totals, **app_totals}.items()}

                # One row per job for the table
                cur.execute(
                    "SELECT j.id, j.title, j.status, COUNT(a.id) AS apps, "
                    "SUM(a.status = 'shortlisted') AS shortlisted, ROUND(AVG(a.score)) AS avg_score "
                    "FROM jobs j LEFT JOIN applications a ON a.job_id = j.id "
                    "WHERE j.recruiter_id = %s GROUP BY j.id ORDER BY j.created_at DESC",
                    (session["user_id"],)
                )
                job_stats = cur.fetchall()
    finally:
        conn.close()

    return render_template("dashboard.html", open_jobs=open_jobs, stats=stats, job_stats=job_stats)


# ---------------- MODULE 2: JOB MANAGEMENT ----------------

def recruiter_only():
    """Returns True if the logged-in user is a recruiter."""
    return session.get("role") == "recruiter"


@app.route("/jobs")
def my_jobs():
    if not recruiter_only():
        flash("Only recruiters can manage jobs.", "warning")
        return redirect(url_for("dashboard"))

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM jobs WHERE recruiter_id = %s ORDER BY created_at DESC",
                (session["user_id"],)
            )
            jobs = cur.fetchall()
    finally:
        conn.close()

    return render_template("jobs.html", jobs=jobs)


@app.route("/jobs/new", methods=["GET", "POST"])
def new_job():
    if not recruiter_only():
        flash("Only recruiters can post jobs.", "warning")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        title = request.form["title"].strip()
        description = request.form["description"].strip()
        raw_skills = request.form["skills"]
        location = request.form["location"].strip()
        experience = request.form["experience"].strip()

        skills = ", ".join(s.strip() for s in raw_skills.split(",") if s.strip())

        if not title or not skills:
            flash("Job title and at least one skill are required.", "danger")
            return render_template("job_form.html")

        conn = get_db()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO jobs (recruiter_id, title, description, required_skills, location, experience) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (session["user_id"], title, description, skills, location, experience)
                )
            conn.commit()
        finally:
            conn.close()

        flash("Job posted!", "success")
        return redirect(url_for("my_jobs"))

    return render_template("job_form.html")


@app.route("/jobs/<int:job_id>/toggle", methods=["POST"])
def toggle_job(job_id):
    if not recruiter_only():
        return redirect(url_for("dashboard"))

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE jobs SET status = IF(status = 'open', 'closed', 'open') "
                "WHERE id = %s AND recruiter_id = %s",
                (job_id, session["user_id"])
            )
        conn.commit()
    finally:
        conn.close()

    flash("Job status updated.", "info")
    return redirect(url_for("my_jobs"))


# ---------------- MODULE 3: RESUME UPLOAD & PARSING (PDF + OCR) ----------------

def clean_text(text):
    """Turn special-font symbols (shown as empty boxes) into normal bullets."""
    return "".join("•" if "\ue000" <= ch <= "\uf8ff" else ch for ch in text).strip()


def ocr_image(img):
    """Reads text from a picture using OCR. Small pictures are enlarged first."""
    img = img.convert("L")  # "L" = grayscale, reads better
    if img.width < 1500:
        scale = 1500 / img.width
        img = img.resize((int(img.width * scale), int(img.height * scale)))
    return pytesseract.image_to_string(img)


def extract_text(path):
    """Reads text from a PDF (with OCR for scanned PDFs) or from a JPG/PNG."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".pdf":
            reader = PdfReader(path)
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
            if not text.strip():
                # Scanned PDF: no real text inside, so read the pictures with OCR
                parts = []
                for page in reader.pages:
                    for picture in page.images:
                        parts.append(ocr_image(picture.image))
                text = "\n".join(parts)
        else:
            with Image.open(path) as img:
                text = ocr_image(img)
        return clean_text(text)
    except Exception:
        return ""


def save_resume(file):
    """Checks the file type, saves it, and reads its text.
    Returns (filename, text) or (None, error message)."""
    ext = os.path.splitext(file.filename)[1].lower() if file and file.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        return None, "Please upload a PDF, JPG or PNG file."

    filename = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
    path = os.path.join(UPLOAD_FOLDER, filename)
    file.save(path)

    text = extract_text(path)
    if not text:
        os.remove(path)
        return None, "Couldn't read any text from this file. Please upload a clearer image or a text-based PDF."
    return filename, text


@app.route("/jobs/<int:job_id>/apply", methods=["GET", "POST"])
def apply_job(job_id):
    if session.get("role") != "candidate":
        flash("Please log in as a candidate to apply.", "warning")
        return redirect(url_for("dashboard"))

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM jobs WHERE id = %s AND status = 'open'", (job_id,))
            job = cur.fetchone()
            if not job:
                flash("This job is not open.", "warning")
                return redirect(url_for("dashboard"))

            cur.execute(
                "SELECT id FROM applications WHERE job_id = %s AND candidate_id = %s",
                (job_id, session["user_id"])
            )
            if cur.fetchone():
                flash("You have already applied for this job. You can update your resume from My Applications.", "info")
                return redirect(url_for("my_applications"))

            if request.method == "POST":
                filename, result = save_resume(request.files.get("resume"))
                if not filename:
                    flash(result, "danger")
                    return render_template("apply.html", job=job)

                cur.execute(
                    "INSERT INTO applications (job_id, candidate_id, resume_file, resume_text) "
                    "VALUES (%s, %s, %s, %s)",
                    (job_id, session["user_id"], filename, result)
                )
                conn.commit()
                flash("Application submitted!", "success")
                return redirect(url_for("my_applications"))
    finally:
        conn.close()

    return render_template("apply.html", job=job)


# ---------------- MODULE 5: SKILL GAP & FEEDBACK (candidate view) ----------------

@app.route("/my-applications")
def my_applications():
    if session.get("role") != "candidate":
        return redirect(url_for("dashboard"))

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT a.*, j.title FROM applications a "
                "JOIN jobs j ON j.id = a.job_id WHERE a.candidate_id = %s ORDER BY a.applied_at DESC",
                (session["user_id"],)
            )
            apps = cur.fetchall()
    finally:
        conn.close()

    return render_template("my_applications.html", apps=apps)


def get_job_and_applicants(job_id):
    """Loads one of this recruiter's jobs and its applicants, best score first."""
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM jobs WHERE id = %s AND recruiter_id = %s", (job_id, session["user_id"]))
            job = cur.fetchone()
            apps = []
            if job:
                cur.execute(
                    "SELECT a.*, u.name, u.email FROM applications a "
                    "JOIN users u ON u.id = a.candidate_id WHERE a.job_id = %s "
                    "ORDER BY a.score IS NULL, a.score DESC, a.applied_at",
                    (job_id,)
                )
                apps = cur.fetchall()
    finally:
        conn.close()
    return job, apps


@app.route("/jobs/<int:job_id>/applicants")
def applicants(job_id):
    if not recruiter_only():
        return redirect(url_for("dashboard"))

    job, apps = get_job_and_applicants(job_id)
    if not job:
        flash("Job not found.", "warning")
        return redirect(url_for("my_jobs"))

    return render_template("applicants.html", job=job, apps=apps)


@app.route("/applications/<int:app_id>/resume")
def view_resume(app_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT a.resume_file, a.candidate_id, j.recruiter_id FROM applications a "
                "JOIN jobs j ON j.id = a.job_id WHERE a.id = %s",
                (app_id,)
            )
            row = cur.fetchone()
    finally:
        conn.close()

    # Only the candidate who applied, or the recruiter who posted the job, can see it
    if not row or session["user_id"] not in (row["candidate_id"], row["recruiter_id"]):
        flash("You can't view this resume.", "warning")
        return redirect(url_for("dashboard"))

    # Show the file in its own format: PDF as PDF, JPG as JPG, PNG as PNG
    mimetype = mimetypes.guess_type(row["resume_file"])[0] or "application/octet-stream"
    return send_from_directory(UPLOAD_FOLDER, row["resume_file"], mimetype=mimetype)


# ---------------- MODULE 4: AI SCREENING ENGINE ----------------

@app.route("/jobs/<int:job_id>/screen", methods=["POST"])
def screen_job(job_id):
    if not recruiter_only():
        return redirect(url_for("dashboard"))

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM jobs WHERE id = %s AND recruiter_id = %s", (job_id, session["user_id"]))
            job = cur.fetchone()
            if not job:
                flash("Job not found.", "warning")
                return redirect(url_for("my_jobs"))

            cur.execute("SELECT id, resume_text, status FROM applications WHERE job_id = %s", (job_id,))
            apps = cur.fetchall()

            for a in apps:
                result = screen_resume(a["resume_text"] or "", job["required_skills"], job["description"] or "")
                new_status = "screened" if a["status"] in ("pending", "screened") else a["status"]
                cur.execute(
                    "UPDATE applications SET score = %s, matched_skills = %s, missing_skills = %s, "
                    "feedback = %s, status = %s WHERE id = %s",
                    (result["score"], ", ".join(result["matched"]), ", ".join(result["missing"]),
                     result["feedback"], new_status, a["id"])
                )
        conn.commit()
    finally:
        conn.close()

    flash(f"AI screened {len(apps)} resume(s).", "success")
    return redirect(url_for("applicants", job_id=job_id))


# ---------------- MODULE 6: SHORTLISTING, STATUS & UPDATE RESUME ----------------

@app.route("/applications/<int:app_id>/status", methods=["POST"])
def set_status(app_id):
    """Recruiter shortlists, rejects, or undoes a decision."""
    if not recruiter_only():
        return redirect(url_for("dashboard"))

    new_status = request.form.get("status")
    if new_status not in ("shortlisted", "rejected", "screened"):
        flash("Invalid action.", "danger")
        return redirect(url_for("my_jobs"))

    conn = get_db()
    try:
        with conn.cursor() as cur:
            # Make sure this application belongs to one of this recruiter's jobs
            cur.execute(
                "SELECT a.job_id FROM applications a JOIN jobs j ON j.id = a.job_id "
                "WHERE a.id = %s AND j.recruiter_id = %s",
                (app_id, session["user_id"])
            )
            row = cur.fetchone()
            if not row:
                flash("Application not found.", "warning")
                return redirect(url_for("my_jobs"))

            cur.execute("UPDATE applications SET status = %s WHERE id = %s", (new_status, app_id))
        conn.commit()
    finally:
        conn.close()

    messages = {
        "shortlisted": ("Candidate shortlisted.", "success"),
        "rejected": ("Candidate rejected.", "secondary"),
        "screened": ("Decision undone.", "info"),
    }
    flash(*messages[new_status])
    return redirect(url_for("applicants", job_id=row["job_id"]))


@app.route("/applications/<int:app_id>/update", methods=["GET", "POST"])
def update_resume(app_id):
    """Candidate replaces their resume, but only before the recruiter decides."""
    if session.get("role") != "candidate":
        return redirect(url_for("dashboard"))

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT a.*, j.title, j.location, j.experience FROM applications a "
                "JOIN jobs j ON j.id = a.job_id WHERE a.id = %s AND a.candidate_id = %s",
                (app_id, session["user_id"])
            )
            application = cur.fetchone()
            if not application:
                flash("Application not found.", "warning")
                return redirect(url_for("my_applications"))

            if application["status"] in ("shortlisted", "rejected"):
                flash("The recruiter has already decided, so the resume can't be changed now.", "warning")
                return redirect(url_for("my_applications"))

            if request.method == "POST":
                filename, result = save_resume(request.files.get("resume"))
                if not filename:
                    flash(result, "danger")
                    return render_template("apply.html", job=application, updating=True)

                cur.execute(
                    "UPDATE applications SET resume_file = %s, resume_text = %s, score = NULL, "
                    "matched_skills = NULL, missing_skills = NULL, feedback = NULL, status = 'pending' "
                    "WHERE id = %s",
                    (filename, result, app_id)
                )
                conn.commit()

                # Delete the old file so the uploads folder stays clean
                old_path = os.path.join(UPLOAD_FOLDER, application["resume_file"])
                if os.path.exists(old_path):
                    os.remove(old_path)

                flash("Resume updated! It will be screened again.", "success")
                return redirect(url_for("my_applications"))
    finally:
        conn.close()

    return render_template("apply.html", job=application, updating=True)


# ---------------- MODULE 7: REPORTS (EXPORT TO EXCEL/CSV) ----------------

@app.route("/jobs/<int:job_id>/export")
def export_applicants(job_id):
    """Downloads the ranked applicant list as a CSV file that opens in Excel."""
    if not recruiter_only():
        return redirect(url_for("dashboard"))

    job, apps = get_job_and_applicants(job_id)
    if not job:
        flash("Job not found.", "warning")
        return redirect(url_for("my_jobs"))

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Rank", "Name", "Email", "AI Score (%)", "Status", "Matched Skills", "Missing Skills", "Applied On"])
    for rank, a in enumerate(apps, start=1):
        writer.writerow([
            rank,
            a["name"],
            a["email"],
            a["score"] if a["score"] is not None else "Not screened",
            a["status"].capitalize(),
            a["matched_skills"] or "",
            a["missing_skills"] or "",
            a["applied_at"].strftime("%d %b %Y"),
        ])

    safe_title = secure_filename(job["title"]) or "job"
    return Response(
        "\ufeff" + output.getvalue(),  # \ufeff helps Excel show the text correctly
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={safe_title}_applicants.csv"},
    )


if __name__ == "__main__":
    app.run(debug=True)