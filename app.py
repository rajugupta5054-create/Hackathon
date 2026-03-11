# =====================================================
# IMPORTS
# =====================================================

from flask import Flask, render_template, request, redirect, session, send_from_directory, flash, url_for
from flask_sqlalchemy import SQLAlchemy
from functools import wraps
from werkzeug.utils import secure_filename
import hashlib
import datetime
import bcrypt
import os
import uuid

# =====================================================
# APP CONFIGURATION
# =====================================================

app = Flask(__name__)
app.secret_key = "supersecretkey"

app.config["SQLALCHEMY_DATABASE_URI"] = "mysql+pymysql://root:root@localhost/digital_thread"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "docx"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

db = SQLAlchemy(app)


# =====================================================
# DATABASE MODELS
# =====================================================

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.LargeBinary)
    role = db.Column(db.String(50))
    is_active = db.Column(db.Boolean, default=True)


class Part(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    part_name = db.Column(db.String(100))
    stage = db.Column(db.String(50))
    performed_by = db.Column(db.String(100))
    updated_by = db.Column(db.String(100))
    timestamp = db.Column(db.String(100))
    hash_value = db.Column(db.String(256))
    file_name = db.Column(db.String(200))


# =====================================================
# HELPER FUNCTIONS
# =====================================================

def generate_hash(data):
    return hashlib.sha256(data.encode()).hexdigest()


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# =====================================================
# SECURITY DECORATORS
# =====================================================

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user" not in session:
            return redirect("/login")
        return f(*args, **kwargs)
    return wrapper


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):

            if "user" not in session:
                return redirect("/login")

            if session.get("role") not in roles:
                return "<h2 style='color:red;text-align:center;'>Access Denied ❌</h2>"

            return f(*args, **kwargs)

        return wrapper
    return decorator


# =====================================================
# ADD PART STAGE WITH ROLE CHECK
# =====================================================

def add_part_stage(part_name, stage, uploaded_file):

    timestamp = str(datetime.datetime.now())

    last_record = Part.query.order_by(Part.id.desc()).first()
    previous_hash = last_record.hash_value if last_record else "0"

    data_string = part_name + stage + session.get("user") + timestamp + previous_hash
    hash_value = generate_hash(data_string)

    filename = None

    if uploaded_file and uploaded_file.filename != "":
        if allowed_file(uploaded_file.filename):
            unique_name = str(uuid.uuid4()) + "_" + secure_filename(uploaded_file.filename)
            uploaded_file.save(os.path.join(app.config["UPLOAD_FOLDER"], unique_name))
            filename = unique_name
        else:
            return "File type not allowed!"

    new_record = Part(
        part_name=part_name,
        stage=stage,
        performed_by=session.get("user"),
        timestamp=timestamp,
        hash_value=hash_value,
        file_name=filename
    )

    db.session.add(new_record)
    db.session.commit()


# =====================================================
# ROUTES
# =====================================================

@app.route("/")
def home():
    return redirect("/login")


# ---------------- LOGIN ----------------

# @app.route("/login", methods=["GET", "POST"])
# def login():

#     if request.method == "POST":

#         email = request.form["email"]
#         password = request.form["password"]

#         user = User.query.filter_by(email=email).first()

#         if user and user.is_active and bcrypt.checkpw(password.encode(), user.password):
#             session["user"] = user.name
#             session["role"] = user.role
#             return redirect("/dashboard")

#         return "Invalid Credentials"

#     return render_template("login.html")


@app.route("/login", methods=["GET","POST"])
def login():

    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        user = User.query.filter_by(email=email).first()

        if user and bcrypt.checkpw(password.encode(), user.password):

            session["user"] = user.name
            session["role"] = user.role.strip()   # IMPORTANT

            return redirect("/dashboard")

        else:
            return "Invalid Login"

    return render_template("login.html")

# ---------------- Forgot Password (Mobile) ----------------
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        mobile = request.form.get("mobile")

        # Example check
        if mobile:
            print("OTP sent to:", mobile)
            return "OTP Sent Successfully"

    return render_template("forgot_password_mobile.html")

# ---------------- OTP Verification ----------------
@app.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():
    if request.method == "POST":
        entered_otp = request.form.get("otp")
        if entered_otp == session.get("forgot_otp"):
            flash("OTP verified! You can reset your password now.", "success")
            return redirect(url_for("reset_password"))
        else:
            flash("Invalid OTP. Try again.", "error")
    return render_template("verify_otp.html")

# ---------------- Password Reset ----------------
@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    if request.method == "POST":
        new_password = request.form.get("password")
        mobile = session.get("mobile")
        if mobile:
            users[mobile]["password"] = new_password
            session.pop("forgot_otp", None)
            session.pop("mobile", None)
            flash("Password reset successfully! You can now login.", "success")
            return redirect(url_for("login"))
    return render_template("reset_password.html")

# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


# ---------------- DASHBOARD ----------------

# @app.route("/dashboard")
# @login_required
# def dashboard():
#     return render_template("dashboard.html", role=session.get("role"))

# @app.route("/dashboard")
# def dashboard():
#     if "role" not in session:
#         return redirect("/login")

#     role = session["role"]

# #     return render_template("dashboard.html", role=role)
# @app.route("/dashboard")
# def dashboard():

#     if "role" not in session:
#         return redirect("/login")

#     role = session["role"]

#     return render_template("dashboard.html", role=role)

@app.route("/dashboard")
@login_required
def dashboard():
    return render_template(
        "dashboard.html",
        role=session.get("role"),
        title="Dashboard"
    )
# ---------------- REGISTER (Admin + SuperAdmin) ----------------

@app.route("/register", methods=["GET", "POST"])
@login_required
@role_required("Admin", "SuperAdmin")
def register():

    if request.method == "POST":

        name = request.form.get("name")
        email = request.form.get("email")
        password = request.form.get("password")
        role = request.form.get("role")

        # 🔹 Basic validation
        if not name or not email or not password or not role:
            return "All fields are required!", 400

        # 🔹 Check if email already exists
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            return "Email already registered!", 400

        # 🔹 Hash password
        hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

        try:
            new_user = User(
                name=name,
                email=email,
                password=hashed_pw,
                role=role,
                is_active=True
            )

            db.session.add(new_user)
            db.session.commit()

            return redirect("/manage_users")

        except Exception as e:
            db.session.rollback()
            return f"Error creating user: {str(e)}", 500

    return render_template("register.html")


# ---------------- MANAGE USERS ----------------

@app.route("/manage_users")
@login_required
@role_required("Admin", "SuperAdmin")
def manage_users():
    users = User.query.all()
    return render_template("manage_users.html", users=users)


@app.route("/delete_user/<int:user_id>", methods=["POST"])
@login_required
@role_required("Admin", "SuperAdmin")
def delete_user(user_id):
    user = User.query.get(user_id)
    if not user:
        flash("User not found.", "error")
        return redirect(url_for("manage_users"))

    if user.role == "SuperAdmin":
        flash("You cannot delete a SuperAdmin!", "error")
        return redirect(url_for("manage_users"))

    db.session.delete(user)
    db.session.commit()
    flash(f"User {user.email} deleted successfully.", "success")
    return redirect(url_for("manage_users"))

@app.route("/create_user", methods=["POST"])
@login_required
@role_required("Admin", "SuperAdmin")
def create_user():
    # Get form data
    name = request.form.get("name")
    email = request.form.get("email")
    password = request.form.get("password")
    role = request.form.get("role")

    # Validate
    if not all([name, email, password, role]):
        flash("All fields are required.", "error")
        return redirect(url_for("manage_users"))

    # Check if email exists
    existing_user = User.query.filter_by(email=email).first()
    if existing_user:
        flash("Email already registered.", "error")
        return redirect(url_for("manage_users"))

    # Hash password and create user
    hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    new_user = User(name=name, email=email, password=hashed_pw, role=role, is_active=True)
    
    db.session.add(new_user)
    db.session.commit()
    flash(f"User {email} created successfully!", "success")
    return redirect(url_for("manage_users"))

# ---------------- CAD ----------------

@app.route("/add_cad", methods=["GET", "POST"])
@login_required
@role_required("Engineer", "Admin", "SuperAdmin")
def add_cad():

    role = session.get("role")

    if role not in ["Engineer", "Admin", "SuperAdmin"]:
        return "Access Denied ❌"

    if request.method == "POST":
        part_name = request.form["part_name"]
        file = request.files.get("file")

        add_part_stage(part_name, "CAD", file)
        return redirect("/cad_page")

    return render_template("add_cad.html")


# ---------------- BUILD ----------------

@app.route("/add_build", methods=["GET", "POST"])
@login_required
def add_build():

    role = session.get("role")

    if role not in ["Operator", "Admin", "SuperAdmin"]:
        return "Access Denied ❌"

    if request.method == "POST":
        part_name = request.form["part_name"]
        file = request.files.get("file")

        add_part_stage(part_name, "BUILD", file)
        return redirect("/build_page")

    return render_template("add_build.html")


# ---------------- INSPECTION ----------------

@app.route("/add_inspection", methods=["GET", "POST"])
@login_required
def add_inspection():

    role = session.get("role")

    if role not in ["Inspector", "Admin", "SuperAdmin"]:
        return "Access Denied ❌"

    if request.method == "POST":
        part_name = request.form["part_name"]
        file = request.files.get("file")

        add_part_stage(part_name, "INSPECTION", file)
        return redirect("/inspection_page")

    return render_template("add_inspection.html")


# ---------------- VIEW PAGES ----------------

@app.route("/cad_page")
@login_required
def cad_page():
    records = Part.query.filter_by(stage="CAD").all()
    return render_template("cad_page.html", records=records)


@app.route("/build_page")
@login_required
def build_page():
    records = Part.query.filter_by(stage="BUILD").all()
    return render_template("build_page.html", records=records)


@app.route("/inspection_page")
@login_required
def inspection_page():
    records = Part.query.filter_by(stage="INSPECTION").all()
    return render_template("inspection_page.html", records=records)


# ---------------- TRACEABILITY ----------------

@app.route("/traceability/<part_name>")
@login_required
def traceability(part_name):

    user_role = session.get("role")

    # Admin and SuperAdmin can see full trace
    if user_role in ["Admin", "SuperAdmin", "Engineer", "Operator", "Inspector"]:
        records = Part.query.filter_by(part_name=part_name).order_by(Part.id).all()

    else:
        # Normal user can see only their stage
        records = Part.query.filter_by(
            part_name=part_name,
            stage=user_role.upper()
        ).order_by(Part.id).all()

    if not records:
        return "No traceability data available for your role."

    return render_template("traceability.html", records=records)

# -------------------- EDIT TRACEABILITY --------------------

@app.route('/edit_trace/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_trace(id):

    record = Part.query.get_or_404(id)

    if request.method == 'POST':
        record.part_name = request.form['part_name']
        record.stage = request.form['stage']
        record.updated_by = request.form["updated_by"]   # IMPORTANT
        record.timestamp = datetime.datetime.now()

        file = request.files.get("file")

        if file and file.filename != "":
            if allowed_file(file.filename):

                filename = str(uuid.uuid4()) + "_" + secure_filename(file.filename)

                file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

                # update database file name
                record.file_name = filename

        db.session.commit()

        return redirect(f"/traceability/{record.part_name}")

    return render_template('edit_trace.html', record=record)

# -------------------- DELETE TRACEABILITY --------------------

@app.route('/delete_trace/<int:id>')
@login_required
def delete_trace(id):

    record = Part.query.get_or_404(id)
    part_name = record.part_name   # Save before delete

    db.session.delete(record)
    db.session.commit()

    return redirect(f"/traceability/{part_name}")

# ---------------- TRACE SEARCH PAGE ----------------

@app.route("/trace_search", methods=["GET", "POST"])
@login_required
def trace_search():
    if request.method == "POST":
        part_name = request.form["part_name"]
        return redirect(f"/traceability/{part_name}")

    return render_template("trace_search.html")

# ---------------- CHANGE ROLE ----------------

@app.route("/change_role/<int:user_id>", methods=["POST"])
@login_required
@role_required("Admin")   # Only Admin & SuperAdmin (based on your decorator)
def change_role(user_id):

    user = User.query.get(user_id)

    if not user:
        return "User not found!"

    # Prevent changing main system admin
    if user.email == "admin@system.com":
        return "Cannot modify main admin!"

    new_role = request.form.get("role")

    # Optional: Validate allowed roles
    allowed_roles = ["SuperAdmin", "Admin", "Engineer", "Operator", "Inspector"]

    if new_role not in allowed_roles:
        return "Invalid role selected!"

    user.role = new_role
    db.session.commit()

    return redirect("/manage_users")

# ---------------- TOGGLE USER STATUS ----------------

@app.route("/toggle_user/<int:user_id>")
@login_required
@role_required("Admin")   # Only Admin & SuperAdmin
def toggle_user(user_id):

    user = User.query.get(user_id)

    if not user:
        return "User not found!"

    # Prevent modifying main system admin
    if user.email == "admin@system.com":
        return "Cannot modify main admin!"

    # Toggle active status
    user.is_active = not user.is_active

    db.session.commit()

    return redirect("/manage_users")

# ---------------- FILE DOWNLOAD ----------------

# @app.route('/download/<path:filename>')
# def download_file(filename):

#     upload_folder = os.path.join(os.getcwd(), 'uploads')
#     file_path = os.path.join(upload_folder, filename)

#     if not os.path.exists(file_path):
#         return "File Not Found!"

#     return send_from_directory(
#         upload_folder,
#         filename,
#         as_attachment=True
#     )

# @app.route('/download/<path:filename>')
# def download_file(filename):
#     # Get absolute path to uploads folder
#     upload_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
#     file_path = os.path.join(upload_folder, filename)
    
#     print(f"Download requested: {filename}")
#     print(f"Looking in: {upload_folder}")
#     print(f"Full path: {file_path}")
#     print(f"Exists: {os.path.exists(file_path)}")
    
#     if not os.path.exists(file_path):
#         return f"File not found: {filename}", 404
    
#     return send_from_directory(
#         upload_folder,
#         filename,
#         as_attachment=True
#     )
    
@app.route('/download/<path:filename>')
def download_file(filename):
    upload_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
    file_path = os.path.join(upload_folder, filename)
    
    if not os.path.exists(file_path):
        return "File Not Found!", 404
    
    # Check if file is an image or PDF that can be viewed in browser
    ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
    
    if ext in ['jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp', 'pdf']:
        # For viewable files, display in browser
        return send_from_directory(upload_folder, filename, as_attachment=False)
    else:
        # For other files, force download
        return send_from_directory(upload_folder, filename, as_attachment=True)
    
    # ---------------- VIEW ALL FILES ----------------

@app.route('/view/<path:filename>')
@login_required
def view_file(filename):
    upload_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
    file_path = os.path.join(upload_folder, filename)
    
    if not os.path.exists(file_path):
        return "File Not Found!", 404
    
    # Get file extension
    ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
    
    # For images and PDFs, display in browser
    if ext in ['jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp']:
        return send_from_directory(upload_folder, filename, mimetype=f'image/{ext if ext != "jpg" else "jpeg"}')
    elif ext == 'pdf':
        return send_from_directory(upload_folder, filename, mimetype='application/pdf')
    elif ext in ['txt', 'py', 'html', 'css', 'js', 'json', 'xml', 'md', 'csv']:
        # For text files, read and display
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            return render_template('view_text.html', filename=filename, content=content)
        except:
            return send_from_directory(upload_folder, filename, as_attachment=True)
    else:
        # For other files, force download
        return send_from_directory(upload_folder, filename, as_attachment=True)

@app.route('/view_files')
@login_required
def view_files():
    # Get all records from database
    all_records = Part.query.order_by(Part.timestamp.desc()).all()
    
    # Group by part name
    parts_dict = {}
    for record in all_records:
        if record.part_name not in parts_dict:
            parts_dict[record.part_name] = []
        parts_dict[record.part_name].append(record)
    
    return render_template("view_files.html", 
                         parts_dict=parts_dict, 
                         total_records=len(all_records))
    
            
# =====================================================
# AUTO CREATE SUPERADMIN
# =====================================================

if __name__ == "__main__":

    with app.app_context():
        db.create_all()

        existing_admin = User.query.filter_by(email="super@system.com").first()

        if not existing_admin:
            hashed_pw = bcrypt.hashpw("admin123".encode('utf-8'), bcrypt.gensalt())

            admin = User(
                name="SuperAdmin",
                email="super@system.com",
                password=hashed_pw,
                role="SuperAdmin",
                is_active=True
            )

            db.session.add(admin)
            db.session.commit()
            print("✅ SuperAdmin created")

    # 🔥 START SERVER HERE
    app.run(debug=True)