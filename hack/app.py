# =====================================================
# IMPORTS
# =====================================================

from flask import Flask, render_template, request, redirect, session, send_from_directory, flash, url_for, jsonify
from flask_sqlalchemy import SQLAlchemy
from functools import wraps
from werkzeug.utils import secure_filename
import hashlib
import datetime
import bcrypt
import os
import uuid
import random
import json
import requests

# =====================================================
# TWILIO — SMS OTP helper
# =====================================================
# Sign up free at https://www.twilio.com/try-twilio
# Console → Account Info → Account SID, Auth Token, Phone Number
#
# Paste your 3 values below (or set as environment variables):
# ─────────────────────────────────────────────────────────────
TWILIO_ACCOUNT_SID  = os.environ.get("TWILIO_ACCOUNT_SID",  "YOUR_TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN   = os.environ.get("TWILIO_AUTH_TOKEN",   "YOUR_TWILIO_AUTH_TOKEN")
TWILIO_FROM_NUMBER  = os.environ.get("TWILIO_FROM_NUMBER",  "YOUR_TWILIO_FROM_NUMBER")
# ─────────────────────────────────────────────────────────────

def send_sms_otp(mobile: str, otp: str) -> dict:
    """Send OTP via Twilio SMS.
    Returns {'return': True} on success or {'return': False, 'message': <error>}.
    mobile should be a 10-digit Indian number; +91 is added automatically.
    """
    if "YOUR_TWILIO" in TWILIO_ACCOUNT_SID:
        return {"return": False, "message": "Twilio credentials not configured."}
    try:
        from twilio.rest import Client
        from twilio.base.exceptions import TwilioRestException

        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        to_number = f"+91{mobile}" if not mobile.startswith("+") else mobile

        message = client.messages.create(
            body=f"Your OTP is {otp}. Valid for 2 minutes. Do not share it with anyone.",
            from_=TWILIO_FROM_NUMBER,
            to=to_number,
        )
        # Twilio returns a status; 'queued' / 'sent' are both success
        if message.sid:
            return {"return": True, "sid": message.sid}
        return {"return": False, "message": "SMS not queued by Twilio."}

    except TwilioRestException as exc:
        return {"return": False, "message": str(exc)}
    except Exception as exc:
        return {"return": False, "message": str(exc)}


# =====================================================
# APP CONFIGURATION
# =====================================================

app = Flask(__name__)
app.secret_key = "supersecretkey"
app.config['SESSION_COOKIE_SECURE'] = False  # Set to True if using HTTPS
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['PERMANENT_SESSION_LIFETIME'] = 3600  # 1 hour

app.config["SQLALCHEMY_DATABASE_URI"] = "mysql+pymysql://root:root@localhost/digital_thread"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

UPLOAD_FOLDER = "uploads"
# Updated ALLOWED_EXTENSIONS to include CAD formats
ALLOWED_EXTENSIONS = {
    # Document formats
    "pdf", "docx", "doc", "txt",
    # Image formats
    "png", "jpg", "jpeg", "gif", "bmp", "tiff",
    # CAD formats
    "stl", "step", "stp", "iges", "igs", "dwg", "dxf",
    "obj", "3dm", "3mf", "fcstd", "sldprt", "sldasm",
    # 3D formats
    "glb", "gltf", "ply", "off",
    # BUILD formats
    "gcode", "nc", "cnc"
}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# CREATE FOLDER IF NOT EXISTS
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
    phone = db.Column(db.String(15), nullable=True)   # 10-digit mobile number


class Part(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    part_id = db.Column(db.String(64), index=True)              # e.g. PT-2026-0001
    part_name = db.Column(db.String(100))
    stage = db.Column(db.String(50))                             # DESIGN / BUILD_PREP / MANUFACTURING / POST_PROCESSING / INSPECTION / DIGITAL_TWIN
    performed_by = db.Column(db.String(100))
    updated_by = db.Column(db.String(100))
    timestamp = db.Column(db.String(100))
    hash_value = db.Column(db.String(256))
    file_name = db.Column(db.String(200))
    file_hash = db.Column(db.String(256))                        # SHA-256 of the uploaded file
    previous_hash = db.Column(db.String(256))                    # chain link
    # Design metadata
    designer_id = db.Column(db.String(100))
    version_number = db.Column(db.String(50))
    material_spec = db.Column(db.String(200))
    # Build-prep metadata
    cad_source_format = db.Column(db.String(20))                 # STL / AMF / 3MF / STEP
    mesh_resolution = db.Column(db.String(50))                   # fine / coarse / numeric
    slicer_software = db.Column(db.String(100))
    gcode_file = db.Column(db.String(200))
    # Manufacturing metadata
    machine_id = db.Column(db.String(100))
    process_type = db.Column(db.String(100))                    # FDM / SLS / SLA / DMLS / MJF
    sensor_temperature = db.Column(db.String(50))
    laser_power = db.Column(db.String(50))
    melt_pool_status = db.Column(db.String(100))
    build_time_minutes = db.Column(db.String(50))
    sensor_log_file = db.Column(db.String(200))
    # Post-processing metadata
    post_operation = db.Column(db.String(200))                   # heat-treatment / support-removal / finishing
    operator_id = db.Column(db.String(100))
    environment_params = db.Column(db.String(200))
    # Inspection metadata
    inspection_type = db.Column(db.String(100))                  # CT / optical / dimensional / mechanical
    inspection_result = db.Column(db.String(50))                 # PASS / FAIL / CONDITIONAL
    report_file = db.Column(db.String(200))
    # Digital twin metadata
    twin_payload = db.Column(db.Text)                            # serialized snapshot
    # Blockchain metadata
    block_index = db.Column(db.Integer)
    user_id = db.Column(db.String(100))
    block_hash = db.Column(db.String(256))

# =====================================================
# HELPER FUNCTIONS
# =====================================================

def generate_hash(data):
    return hashlib.sha256(data.encode()).hexdigest()


def allowed_file(filename):
    return True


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
                return "<h2 style='color:red;text-align:center;'>Access Denied âŒ</h2>"
            return f(*args, **kwargs)
        return wrapper
    return decorator


# =====================================================
# ADD PART STAGE WITH ROLE CHECK
# =====================================================

def add_part_stage(part_name, stage, uploaded_file, extra=None):
    """Create a stage record for `part_name` and append a new blockchain link.

    `extra` is an optional dict carrying all the stage-specific metadata
    (designer_id, version, material, machine_id, sensor data, etc.).
    The chain links every new block to the previous block's hash so the
    workflow is fully tamper-evident.
    """
    extra = extra or {}
    timestamp = str(datetime.datetime.now())

    last_record = Part.query.order_by(Part.id.desc()).first()
    previous_hash = last_record.hash_value if last_record else "0" * 64

    current_user = session.get("user", "unknown")
    user_id = str(session.get("user_id", ""))

    # Stable part id (one per part_name) so blocks can be grouped by part.
    part_id = extra.get("part_id")
    if not part_id:
        existing = Part.query.filter_by(part_name=part_name).first()
        part_id = existing.part_id if existing and existing.part_id else \
            "PT-" + datetime.datetime.now().strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:6].upper()

    filename = None
    file_hash = ""

    if uploaded_file and hasattr(uploaded_file, 'filename') and uploaded_file.filename != "":
        if allowed_file(uploaded_file.filename):
            unique_name = str(uuid.uuid4()) + "_" + secure_filename(uploaded_file.filename)
            file_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
            uploaded_file.save(file_path)
            filename = unique_name
            # Hash the bytes that were actually persisted
            with open(file_path, 'rb') as f:
                file_hash = hashlib.sha256(f.read()).hexdigest()
        else:
            return None

    # Build the canonical data string used to compute the block hash.
    # The data dict is serialised in a stable order so re-hashing is reproducible.
    canonical = {
        "part_id": part_id,
        "part_name": part_name,
        "stage": stage,
        "performed_by": current_user,
        "user_id": user_id,
        "machine_id": extra.get("machine_id", ""),
        "timestamp": timestamp,
        "file_hash": file_hash,
        "previous_hash": previous_hash,
        "metadata": {k: v for k, v in extra.items() if k not in {"part_id", "machine_id"}},
    }
    data_string = json.dumps(canonical, sort_keys=True, default=str)
    hash_value = generate_hash(data_string)

    block_index = (last_record.block_index + 1) if (last_record and last_record.block_index is not None) \
        else (Part.query.count() + 1)

    new_record = Part(
        part_id=part_id,
        part_name=part_name,
        stage=stage,
        performed_by=current_user,
        updated_by=current_user,
        user_id=user_id,
        timestamp=timestamp,
        hash_value=hash_value,
        block_hash=hash_value,
        previous_hash=previous_hash,
        file_name=filename,
        file_hash=file_hash,
        block_index=block_index,
        designer_id=extra.get("designer_id"),
        version_number=extra.get("version_number"),
        material_spec=extra.get("material_spec"),
        cad_source_format=extra.get("cad_source_format"),
        mesh_resolution=extra.get("mesh_resolution"),
        slicer_software=extra.get("slicer_software"),
        gcode_file=extra.get("gcode_file"),
        machine_id=extra.get("machine_id"),
        process_type=extra.get("process_type"),
        sensor_temperature=extra.get("sensor_temperature"),
        laser_power=extra.get("laser_power"),
        melt_pool_status=extra.get("melt_pool_status"),
        build_time_minutes=extra.get("build_time_minutes"),
        sensor_log_file=extra.get("sensor_log_file"),
        post_operation=extra.get("post_operation"),
        operator_id=extra.get("operator_id"),
        environment_params=extra.get("environment_params"),
        inspection_type=extra.get("inspection_type"),
        inspection_result=extra.get("inspection_result"),
        report_file=extra.get("report_file"),
        twin_payload=extra.get("twin_payload"),
    )

    db.session.add(new_record)
    db.session.commit()
    return filename, part_id, hash_value


WORKFLOW_STAGES = ["DESIGN", "BUILD_PREP", "MANUFACTURING",
                   "POST_PROCESSING", "INSPECTION", "DIGITAL_TWIN"]


def allowed_stages_for_role(role):
    return {
        "Engineer":   ["DESIGN", "BUILD_PREP", "DIGITAL_TWIN"],
        "Operator":   ["MANUFACTURING", "POST_PROCESSING"],
        "Inspector":  ["INSPECTION"],
        "Admin":      WORKFLOW_STAGES,
        "SuperAdmin": WORKFLOW_STAGES,
    }.get(role, [])


# =====================================================
# ROUTES
# =====================================================

@app.route("/")
def home():
    return redirect("/login")

# ---------------- ABOUT PAGE ----------------
@app.route("/about_page")
@login_required
def about_page():
    return render_template("about.html")

# ---------------- CONTACT PAGE ----------------
@app.route("/contact")
@login_required
def contact():
    return render_template("contact.html")

# ---------------- HELP PAGE ----------------
@app.route("/help")
@login_required
def help_page():
    return render_template("help.html")

# ---------------- LOGIN ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        user = User.query.filter_by(email=email).first()

        if user and user.is_active and bcrypt.checkpw(password.encode(), user.password):
            # Clear any existing session
            session.clear()

            # Set session variables
            session.permanent = True
            session["user"] = user.name
            session["role"] = user.role
            session["email"] = user.email
            session["user_id"] = user.id

            print(f"User logged in: {user.name}, Role: {user.role}")
            print(f"Session data: {dict(session)}")

            return redirect("/dashboard")

        return "Invalid Credentials"

    return render_template("login.html")

# ---------------- Forgot Password (Mobile) ----------------
# @app.route("/forgot-password", methods=["GET", "POST"])
# def forgot_password():
#     if request.method == "POST":
#         mobile = request.form.get("mobile")
#         if mobile:
#             print("OTP sent to:", mobile)
#             return "OTP Sent Successfully"
#     return render_template("forgot_password_mobile.html")

# @app.route('/send-otp', methods=['POST'])
# def send_otp():
#     phone = request.form.get('phone')
#     if not phone or not phone.isdigit() or len(phone) != 10:
#         return jsonify({'status': 'error', 'message': 'Invalid phone number'}), 400

#     otp = str(random.randint(100000, 999999))
#     session['otp'] = otp
#     session['otp_phone'] = phone

#     API_KEY = "YOUR_FAST2SMS_API_KEY"   # â† paste your key here
#     try:
#         r = requests.get(
#             f"https://www.fast2sms.com/dev/bulkV2",
#             params={
#                 'authorization': API_KEY,
#                 'route': 'otp',
#                 'variables_values': otp,
#                 'flash': 0,
#                 'numbers': phone
#             },
#             timeout=10
#         )
#         data = r.json()
#         if data.get('return'):
#             return jsonify({'status': 'sent'})
#         else:
#             return jsonify({'status': 'error', 'message': data.get('message', 'SMS failed')}), 500
#     except Exception as e:
#         return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        mobile = request.form.get("mobile")
        if mobile:
            print("OTP sent to:", mobile)
            return "OTP Sent Successfully"
    return render_template("forgot_password_mobile.html")

# ---------------- SEND OTP  ----------------

# Set DEMO_SMS_MODE=1 to skip real SMS and print the OTP to the console.
# Useful for local development when Twilio credentials are not configured.
DEMO_SMS_MODE = os.environ.get("DEMO_SMS_MODE", "0") == "1"

@app.route('/send-otp', methods=['POST'])
def send_otp():
    """Send OTP via Twilio SMS. Falls back to console/demo mode if
    Twilio is not configured or DEMO_SMS_MODE=1 is set.
    """
    phone = request.form.get('phone')
    if not phone or not phone.isdigit() or len(phone) != 10:
        return jsonify({'status': 'error', 'message': 'Invalid phone number'}), 400

    # ── Validate: phone must belong to a registered user ──────────────────
    user = User.query.filter_by(phone=phone).first()
    if not user:
        return jsonify({'status': 'error', 'message': 'No account found with this mobile number.'}), 404

    otp = str(random.randint(100000, 999999))
    session['otp'] = otp
    session['otp_phone'] = phone

    if DEMO_SMS_MODE:
        print(f"\n{'='*50}")
        print(f"  [DEMO OTP]  Phone: {phone}   OTP: {otp}")
        print(f"{'='*50}\n")
        return jsonify({'status': 'sent', 'demo': True})

    # ── Send via Twilio ──────────────────────────────────────────────────────
    result = send_sms_otp(phone, otp)
    if result.get('return'):
        return jsonify({'status': 'sent'})

    # SMS failed — fall back to console / demo
    error_msg = result.get('message', 'SMS delivery failed')
    print(f"\n{'='*50}")
    print(f"  [SMS ERROR] {error_msg}")
    print(f"  [DEMO OTP]  Phone: {phone}   OTP: {otp}")
    print(f"{'='*50}\n")
    return jsonify({'status': 'sent', 'demo': True, 'otp': otp})




# ---------------- OTP Verification ----------------
# @app.route('/verify-otp', methods=['POST'])
# def verify_otp():
#     entered = request.form.get('otp')
#     if entered == session.get('otp'):
#         session['otp_verified'] = True
#         return jsonify({'status': 'verified'})
#     return jsonify({'status': 'invalid'}), 400

@app.route('/verify-otp', methods=['POST'])
def verify_otp():
    entered = request.form.get('otp')
    if entered == session.get('otp'):
        session['otp_verified'] = True
        return jsonify({'status': 'verified'})
    return jsonify({'status': 'invalid'}), 400


# ---------------- Password Reset ----------------
# @app.route('/reset-password', methods=['POST'])
# def reset_password():
#     if not session.get('otp_verified'):
#         return jsonify({'status': 'error', 'message': 'OTP not verified'}), 403
#     phone = session.get('otp_phone')
#     new_password = request.form.get('password')
#     # find user by phone and update bcrypt hash
#     user = User.query.filter_by(phone=phone).first()
#     if not user:
#         return jsonify({'status': 'error', 'message': 'Phone not found'}), 404
#     user.password = bcrypt.generate_password_hash(new_password).decode('utf-8')
#     db.session.commit()
#     session.pop('otp', None)
#     session.pop('otp_verified', None)
#     return jsonify({'status': 'reset'})

@app.route('/reset-password', methods=['POST'])
def reset_password():
    if not session.get('otp_verified'):
        return jsonify({'status': 'error', 'message': 'OTP not verified'}), 403
    phone = session.get('otp_phone')
    new_password = request.form.get('password')
    user = User.query.filter_by(phone=phone).first()
    if not user:
        return jsonify({'status': 'error', 'message': 'Phone not found'}), 404
    user.password = bcrypt.generate_password_hash(new_password).decode('utf-8')
    db.session.commit()
    session.pop('otp', None)
    session.pop('otp_verified', None)
    return jsonify({'status': 'reset'})


# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

# ---------------- DASHBOARD ----------------
@app.route("/dashboard")
@login_required
def dashboard():
    active_users = User.query.filter_by(is_active=True).count()
    cad_count = Part.query.filter_by(stage="DESIGN").count()
    build_count = Part.query.filter_by(stage="MANUFACTURING").count()
    inspection_count = Part.query.filter_by(stage="INSPECTION").count()
    return render_template(
        "dashboard.html",
        role=session.get("role"),
        title="Dashboard",
        active_users=active_users,
        cad_count=cad_count,
        build_count=build_count,
        inspection_count=inspection_count,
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
        phone = request.form.get("phone", "").strip() or None

        if not name or not email or not password or not role:
            return "All fields are required!", 400

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            return "Email already registered!", 400

        hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

        try:
            new_user = User(
                name=name,
                email=email,
                password=hashed_pw,
                role=role,
                is_active=True,
                phone=phone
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
def manage_users():
    users = User.query.all()
    total_users = len(users)
    active_users = sum(1 for u in users if u.is_active)
    inactive_users = sum(1 for u in users if not u.is_active)
    admin_users = sum(1 for u in users if u.role == "Admin")

    return render_template(
        "manage_users.html",
        users=users,
        total_users=total_users,
        active_users=active_users,
        inactive_users=inactive_users,
        admin_users=admin_users
    )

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
    name = request.form.get("name")
    email = request.form.get("email")
    password = request.form.get("password")
    role = request.form.get("role")
    phone = request.form.get("phone", "").strip() or None

    if not all([name, email, password, role]):
        flash("All fields are required.", "error")
        return redirect(url_for("manage_users"))

    existing_user = User.query.filter_by(email=email).first()
    if existing_user:
        flash("Email already registered.", "error")
        return redirect(url_for("manage_users"))

    hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    new_user = User(name=name, email=email, password=hashed_pw, role=role, is_active=True, phone=phone)

    db.session.add(new_user)
    db.session.commit()
    flash(f"User {email} created successfully!", "success")
    return redirect(url_for("manage_users"))

# ---------------- DESIGN STAGE (CAD creation) ----------------
@app.route("/add_cad", methods=["GET", "POST"])
@login_required
def add_cad():
    role = session.get("role")
    if role not in ["Engineer", "Admin", "SuperAdmin"]:
        return "<h2 style='color:red;text-align:center;margin-top:50px;'>Access Denied &mdash; Engineers only</h2>"

    if request.method == "POST":
        part_name = request.form.get("part_name", "").strip()
        file = request.files.get("cad_file")
        if not part_name:
            flash("Part name is required", "error"); return redirect(request.url)
        if not file or file.filename == "":
            flash("No file selected", "error"); return redirect(request.url)
        if not allowed_file(file.filename):
            flash("File type not allowed.", "error"); return redirect(request.url)

        extra = {
            "designer_id": request.form.get("designer_id", ""),
            "version_number": request.form.get("version_number", "1.0"),
            "material_spec": request.form.get("material_spec", ""),
        }
        result = add_part_stage(part_name, "DESIGN", file, extra)
        if result:
            flash(f"Design '{part_name}' sealed on blockchain (hash {result[2][:10]}...)", "success")
        else:
            flash("Error uploading file", "error")
        return redirect("/cad_page")
    return render_template("add_cad.html")

# ---------------- CAD PAGE ----------------
@app.route("/cad_page")
@login_required
def cad_page():
    role = session.get("role")
    if role not in ["Engineer", "Admin", "SuperAdmin"]:
        return "Access Denied"
    records = Part.query.filter_by(stage="DESIGN").order_by(Part.id.desc()).all()
    return render_template("cad_page.html", records=records)


# ---------------- BUILD PREPARATION (mesh / slicing) ----------------
@app.route("/add_build_prep", methods=["GET", "POST"])
@login_required
def add_build_prep():
    role = session.get("role")
    if role not in ["Engineer", "Admin", "SuperAdmin"]:
        return "Access Denied &mdash; Engineers only"
    if request.method == "POST":
        part_name = request.form.get("part_name", "").strip()
        cad_format = request.form.get("cad_source_format", "STL")
        mesh_resolution = request.form.get("mesh_resolution", "fine")
        slicer_software = request.form.get("slicer_software", "")
        file = request.files.get("mesh_file")
        if not part_name:
            flash("Part name is required", "error"); return redirect(request.url)
        if not file or file.filename == "":
            flash("Mesh / G-code file is required", "error"); return redirect(request.url)
        if not allowed_file(file.filename):
            flash("File type not allowed.", "error"); return redirect(request.url)
        extra = {
            "cad_source_format": cad_format,
            "mesh_resolution": mesh_resolution,
            "slicer_software": slicer_software,
            "gcode_file": file.filename,
        }
        result = add_part_stage(part_name, "BUILD_PREP", file, extra)
        if result:
            flash(f"Build-prep step recorded for '{part_name}'.", "success")
        else:
            flash("Error uploading file", "error")
        return redirect("/build_prep_page")
    return render_template("add_build_prep.html")

@app.route("/build_prep_page")
@login_required
def build_prep_page():
    records = Part.query.filter_by(stage="BUILD_PREP").order_by(Part.id.desc()).all()
    return render_template("build_prep_page.html", records=records)


# ---------------- ADDITIVE MANUFACTURING (machine / sensor data) ----------------
@app.route("/add_manufacturing", methods=["GET", "POST"])
@login_required
def add_manufacturing():
    role = session.get("role")
    if role not in ["Operator", "Admin", "SuperAdmin"]:
        return "<h2 style='color:red;text-align:center;margin-top:50px;'>Access Denied &mdash; Operators only</h2>"
    if request.method == "POST":
        part_name = request.form.get("part_name", "").strip()
        machine_id = request.form.get("machine_id", "")
        process_type = request.form.get("process_type", "")
        sensor_temperature = request.form.get("sensor_temperature", "")
        laser_power = request.form.get("laser_power", "")
        melt_pool_status = request.form.get("melt_pool_status", "")
        build_time_minutes = request.form.get("build_time_minutes", "")
        file = request.files.get("sensor_log")
        if not part_name or not machine_id:
            flash("Part name and machine ID are required", "error"); return redirect(request.url)
        if not file or file.filename == "":
            flash("Sensor log file is required", "error"); return redirect(request.url)
        if not allowed_file(file.filename):
            flash("File type not allowed.", "error"); return redirect(request.url)
        extra = {
            "machine_id": machine_id,
            "process_type": process_type,
            "sensor_temperature": sensor_temperature,
            "laser_power": laser_power,
            "melt_pool_status": melt_pool_status,
            "build_time_minutes": build_time_minutes,
            "sensor_log_file": file.filename,
        }
        result = add_part_stage(part_name, "MANUFACTURING", file, extra)
        if result:
            flash(f"Manufacturing log sealed for '{part_name}'.", "success")
        else:
            flash("Error uploading file", "error")
        return redirect("/manufacturing_page")
    return render_template("add_manufacturing.html")

@app.route("/manufacturing_page")
@login_required
def manufacturing_page():
    records = Part.query.filter_by(stage="MANUFACTURING").order_by(Part.id.desc()).all()
    return render_template("manufacturing_page.html", records=records)


# ---------------- POST-PROCESSING ----------------
@app.route("/add_post_processing", methods=["GET", "POST"])
@login_required
def add_post_processing():
    role = session.get("role")
    if role not in ["Operator", "Admin", "SuperAdmin"]:
        return "<h2 style='color:red;text-align:center;margin-top:50px;'>Access Denied &mdash; Operators only</h2>"
    if request.method == "POST":
        part_name = request.form.get("part_name", "").strip()
        post_operation = request.form.get("post_operation", "")
        operator_id = request.form.get("operator_id", "")
        environment_params = request.form.get("environment_params", "")
        file = request.files.get("post_file")
        if not part_name or not post_operation:
            flash("Part name and post-process operation are required", "error"); return redirect(request.url)
        if not file or file.filename == "":
            flash("Evidence file is required", "error"); return redirect(request.url)
        if not allowed_file(file.filename):
            flash("File type not allowed.", "error"); return redirect(request.url)
        machine_id = request.form.get("machine_id", "")
        extra = {
            "post_operation": post_operation,
            "operator_id": operator_id,
            "environment_params": environment_params,
            "machine_id": machine_id,
        }
        result = add_part_stage(part_name, "POST_PROCESSING", file, extra)
        if result:
            flash(f"Post-processing record added for '{part_name}'.", "success")
        else:
            flash("Error uploading file", "error")
        return redirect("/post_processing_page")
    return render_template("add_post_processing.html")

@app.route("/post_processing_page")
@login_required
def post_processing_page():
    records = Part.query.filter_by(stage="POST_PROCESSING").order_by(Part.id.desc()).all()
    return render_template("post_processing_page.html", records=records)


# ---------------- INSPECTION (CT/optical/dimensional/mechanical) ----------------
@app.route("/add_inspection", methods=["GET", "POST"])
@login_required
def add_inspection():
    role = session.get("role")
    if role not in ["Inspector", "Admin", "SuperAdmin"]:
        return "<h2 style='color:red;text-align:center;margin-top:50px;'>Access Denied &mdash; Inspectors only</h2>"
    if request.method == "POST":
        part_name = request.form.get("part_name", "").strip()
        inspection_type = request.form.get("inspection_type", "")
        inspection_result = request.form.get("inspection_result", "PASS")
        file = request.files.get("inspection_file")
        if not part_name or not inspection_type:
            flash("Part name and inspection type are required", "error"); return redirect(request.url)
        if not file or file.filename == "":
            flash("Inspection report file is required", "error"); return redirect(request.url)
        if not allowed_file(file.filename):
            flash("File type not allowed.", "error"); return redirect(request.url)
        extra = {
            "inspection_type": inspection_type,
            "inspection_result": inspection_result,
            "report_file": file.filename,
        }
        result = add_part_stage(part_name, "INSPECTION", file, extra)
        if result:
            flash(f"Inspection certificate generated for '{part_name}'.", "success")
        else:
            flash("Error uploading file", "error")
        return redirect("/inspection_page")
    return render_template("add_inspection.html")

@app.route("/inspection_page")
@login_required
def inspection_page():
    records = Part.query.filter_by(stage="INSPECTION").order_by(Part.id.desc()).all()
    return render_template("inspection_page.html", records=records)


# ---------------- DIGITAL TWIN (auto-snapshot of all stages) ----------------
@app.route("/digital_twin/<part_name>")
@login_required
def digital_twin(part_name):
    role = session.get("role")
    if role not in ["Engineer", "Admin", "SuperAdmin"]:
        return "Access Denied"
    records = Part.query.filter_by(part_name=part_name).order_by(Part.id).all()
    if not records:
        flash("No records yet for this part.", "error")
        return redirect("/dashboard")
    # Build a JSON snapshot of every prior stage.
    twin = {
        "part_id": records[0].part_id,
        "part_name": part_name,
        "generated_at": str(datetime.datetime.now()),
        "stages": [
            {
                "stage": r.stage,
                "timestamp": r.timestamp,
                "performed_by": r.performed_by,
                "machine_id": r.machine_id,
                "file_name": r.file_name,
                "file_hash": r.file_hash,
                "block_hash": r.hash_value,
                "previous_hash": r.previous_hash,
                "metadata": {
                    "designer_id": r.designer_id,
                    "version_number": r.version_number,
                    "material_spec": r.material_spec,
                    "cad_source_format": r.cad_source_format,
                    "mesh_resolution": r.mesh_resolution,
                    "slicer_software": r.slicer_software,
                    "process_type": r.process_type,
                    "sensor_temperature": r.sensor_temperature,
                    "laser_power": r.laser_power,
                    "melt_pool_status": r.melt_pool_status,
                    "build_time_minutes": r.build_time_minutes,
                    "post_operation": r.post_operation,
                    "operator_id": r.operator_id,
                    "environment_params": r.environment_params,
                    "inspection_type": r.inspection_type,
                    "inspection_result": r.inspection_result,
                },
            }
            for r in records
        ],
    }
    payload = json.dumps(twin, indent=2, default=str)
    # Persist the twin on the chain as a DIGITAL_TWIN stage.
    add_part_stage(
        part_name=part_name,
        stage="DIGITAL_TWIN",
        uploaded_file=None,
        extra={"twin_payload": payload, "machine_id": "DIGITAL-TWIN-ENGINE"},
    )
    return render_template("digital_twin.html", twin=twin, payload=payload)


# ---------------- RETAIN BACKWARD-COMPAT ROUTE NAMES ----------------
@app.route("/add_build", methods=["GET", "POST"])
@login_required
def add_build():
    """Deprecated: forwards to the build-prep workflow."""
    return redirect(url_for("add_build_prep"))

@app.route("/build_page")
@login_required
def build_page():
    return redirect(url_for("build_prep_page"))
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

# ---------------- EDIT TRACEABILITY ----------------
@app.route('/edit_trace/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_trace(id):
    record = Part.query.get_or_404(id)

    if request.method == 'POST':
        record.part_name = request.form['part_name']
        record.stage = request.form['stage']
        record.updated_by = session.get("user", "unknown")
        record.timestamp = str(datetime.datetime.now())

        file = request.files.get("file")

        if file and file.filename != "":
            if allowed_file(file.filename):
                filename = str(uuid.uuid4()) + "_" + secure_filename(file.filename)
                file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
                record.file_name = filename

        db.session.commit()
        return redirect(f"/traceability/{record.part_name}")

    return render_template('edit_trace.html', record=record)

# ---------------- DELETE TRACEABILITY ----------------
@app.route('/delete_trace/<int:id>')
@login_required
def delete_trace(id):
    record = Part.query.get_or_404(id)
    part_name = record.part_name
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
@role_required("Admin", "SuperAdmin")
def change_role(user_id):
    user = User.query.get(user_id)
    if not user:
        return "User not found!"
    if user.email == "super@system.com":
        return "Cannot modify main admin!"
    new_role = request.form.get("role")
    allowed_roles = ["SuperAdmin", "Admin", "Engineer", "Operator", "Inspector"]
    if new_role not in allowed_roles:
        return "Invalid role selected!"
    user.role = new_role
    db.session.commit()
    return redirect(url_for("manage_users"))

# ---------------- TOGGLE USER STATUS ----------------
@app.route("/toggle_user/<int:user_id>")
@login_required
@role_required("Admin", "SuperAdmin")
def toggle_user(user_id):
    user = User.query.get(user_id)
    if not user:
        return "User not found!"

    if user.email == "super@system.com":
        return "Cannot modify main admin!"

    user.is_active = not user.is_active
    db.session.commit()
    return redirect("/manage_users")

# ---------------- FILE DOWNLOAD ----------------
@app.route('/download/<path:filename>')
@login_required
def download_file(filename):
    upload_folder = os.path.abspath(app.config["UPLOAD_FOLDER"])
    file_path = os.path.join(upload_folder, filename)

    if not os.path.exists(file_path):
        alt_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
        alt_path = os.path.join(alt_folder, filename)
        if os.path.exists(alt_path):
            upload_folder = alt_folder
            file_path = alt_path

    print(f"Download requested: {filename}")
    print(f"Looking in: {upload_folder}")
    print(f"Full path: {file_path}")
    print(f"Exists: {os.path.exists(file_path)}")

    if not os.path.exists(file_path):
        flash(f"File not found: {filename}", "error")
        return f"File not found: {filename}", 404

    # Check if file is an image or PDF that can be viewed in browser
    ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''

    if ext in ['jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp', 'pdf']:
        # For viewable files, display in browser
        return send_from_directory(upload_folder, filename, as_attachment=False)
    else:
        # For other files, force download
        return send_from_directory(upload_folder, filename, as_attachment=True)

# ---------------- VIEW FILE ----------------
@app.route('/view/<path:filename>')
@login_required
def view_file(filename):
    upload_folder = os.path.abspath(app.config["UPLOAD_FOLDER"])
    file_path = os.path.join(upload_folder, filename)

    if not os.path.exists(file_path):
        alt_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
        alt_path = os.path.join(alt_folder, filename)
        if os.path.exists(alt_path):
            upload_folder = alt_folder
            file_path = alt_path

    if not os.path.exists(file_path):
        return "File Not Found!", 404

    ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''

    if ext in ['jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp']:
        return send_from_directory(upload_folder, filename, mimetype=f'image/{ext if ext != "jpg" else "jpeg"}')
    elif ext == 'pdf':
        return send_from_directory(upload_folder, filename, mimetype='application/pdf')
    elif ext in ['txt', 'py', 'html', 'css', 'js', 'json', 'xml', 'md', 'csv']:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            return render_template('view_text.html', filename=filename, content=content)
        except:
            return send_from_directory(upload_folder, filename, as_attachment=True)
    else:
        return send_from_directory(upload_folder, filename, as_attachment=True)

# ---------------- VIEW FILES PAGE ----------------
@app.route('/view_files')
@login_required
def view_files():
    all_records = Part.query.order_by(Part.timestamp.desc()).all()

    parts_dict = {}
    for record in all_records:
        if record.part_name not in parts_dict:
            parts_dict[record.part_name] = []
        parts_dict[record.part_name].append(record)

    return render_template("view_files.html",
                         parts_dict=parts_dict,
                         total_records=len(all_records))

# # ---------------- BLOCKCHAIN LEDGER PAGE ----------------
# @app.route("/blockchain")
# @login_required
# def blockchain():  # Changed to match url_for calls
#     # ... your code ...
#     try:
#         records = Part.query.order_by(Part.id).all()
#         ledger = []

#         # Add a GENESIS block first if there are no records
#         if not records:
#             genesis_hash = hashlib.sha256(b"TraceForge Genesis Block").hexdigest()
#             ledger.append({
#                 'block_number': 0,
#                 'timestamp': str(datetime.datetime.now()),
#                 'data': 'TraceForge Genesis Block â€” Chain Initialized',
#                 'hash': genesis_hash,
#                 'previous_hash': '0' * 64,
#                 'transaction_type': 'GENESIS',
#                 'nonce': 0
#             })
#         else:
#             # Build ledger from DB records
#             for i, record in enumerate(records):
#                 # Safely get previous hash
#                 if i == 0:
#                     previous_hash = '0' * 64
#                 else:
#                     prev = records[i - 1]
#                     previous_hash = prev.hash_value if prev.hash_value else f"hash_{i}"

#                 current_hash = record.hash_value if record.hash_value else hashlib.sha256(
#                     f"{record.part_name}{record.stage}{record.timestamp}{previous_hash}".encode()
#                 ).hexdigest()

#                 # Determine transaction type label
#                 stage = record.stage.upper() if record.stage else "TRANSACTION"
#                 if i == 0 and not record.stage:
#                     stage = "GENESIS"

#                 ledger.append({
#                     'block_number': i + 1,
#                     'timestamp': record.timestamp,
#                     'data': f"Part: {record.part_name} | Stage: {record.stage} | By: {record.performed_by}",
#                     'hash': current_hash,
#                     'previous_hash': previous_hash,
#                     'transaction_type': stage,
#                     'nonce': i * 100
#                 })

#         # Validate chain integrity
#         is_valid = True
#         for i in range(1, len(ledger)):
#             if ledger[i]['previous_hash'] != ledger[i - 1]['hash']:
#                 is_valid = False
#                 break

#         return render_template(
#             "blockchain.html",
#             ledger=ledger,
#             total_blocks=len(ledger),
#             is_valid=is_valid
#         )

#     except Exception as e:
#         print(f"Blockchain error: {e}")
#         return render_template(
#             "blockchain.html",
#             ledger=[],
#             total_blocks=0,
#             is_valid=False
#         )

# # ---------------- API: VALIDATE BLOCKCHAIN ----------------
# @app.route("/api/blockchain/validate")
# @login_required
# def validate_blockchain():
#     try:
#         records = Part.query.order_by(Part.id).all()

#         is_valid = True
#         for i in range(1, len(records)):
#             current = records[i]
#             previous = records[i - 1]

#             # Both must have hash values to validate
#             if current.hash_value and previous.hash_value:
#                 # Recompute the expected hash for the current record
#                 expected_hash = hashlib.sha256(
#                     f"{current.part_name}{current.stage}{current.performed_by}{current.timestamp}{previous.hash_value}".encode()
#                 ).hexdigest()

#                 if current.hash_value != expected_hash:
#                     is_valid = False
#                     break

#         return jsonify({
#             'valid': is_valid,
#             'message': 'âœ… Blockchain is valid & immutable!' if is_valid else 'âŒ Blockchain integrity check failed!',
#             'total_blocks': len(records)
#         })

#     except Exception as e:
#         print(f"Validate blockchain error: {e}")
#         return jsonify({
#             'valid': False,
#             'message': f'Error during validation: {str(e)}',
#             'total_blocks': 0
#         }), 500
# ---------------- BLOCKCHAIN LEDGER PAGE ----------------
@app.route("/blockchain_ledger")
@login_required
def blockchain_ledger():
    try:
        print("=" * 50)
        print("Starting blockchain_ledger route")

        # Try to query the database
        try:
            records = Part.query.order_by(Part.id).all()
            print(f"Successfully queried database. Found {len(records)} records")
        except Exception as db_error:
            print(f"DATABASE ERROR: {str(db_error)}")
            import traceback
            traceback.print_exc()
            # Return error info to template
            return render_template(
                "blockchain.html",
                ledger=[{
                    'block_number': 0,
                    'timestamp': str(datetime.datetime.now()),
                    'data': f'Database Error: {str(db_error)}',
                    'hash': '0' * 64,
                    'previous_hash': '0' * 64,
                    'transaction_type': 'ERROR',
                    'nonce': 0
                }],
                total_blocks=1,
                is_valid=False
            )

        ledger = []

        # Add a GENESIS block first if there are no records
        if not records:
            print("No records found, creating genesis block")
            genesis_hash = hashlib.sha256(b"TraceForge Genesis Block").hexdigest()
            ledger.append({
                'block_number': 0,
                'timestamp': str(datetime.datetime.now()),
                'data': 'TraceForge Genesis Block â€” Chain Initialized',
                'hash': genesis_hash,
                'previous_hash': '0' * 64,
                'transaction_type': 'GENESIS',
                'nonce': 0
            })
        else:
            # Build ledger from DB records
            for i, record in enumerate(records):
                try:
                    print(f"Processing record {i}: ID={getattr(record, 'id', 'N/A')}")

                    # Safely get attributes with defaults
                    part_name = getattr(record, 'part_name', 'Unknown')
                    stage = getattr(record, 'stage', 'Unknown')
                    performed_by = getattr(record, 'performed_by', 'System')

                    # Handle timestamp safely
                    if hasattr(record, 'timestamp') and record.timestamp:
                        if isinstance(record.timestamp, datetime.datetime):
                            timestamp_str = record.timestamp.strftime('%Y-%m-%d %H:%M:%S')
                        else:
                            timestamp_str = str(record.timestamp)
                    else:
                        timestamp_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

                    # Safely get previous hash
                    if i == 0:
                        previous_hash = '0' * 64
                    else:
                        prev = records[i - 1]
                        previous_hash = getattr(prev, 'hash_value', f"hash_{i}") or f"hash_{i}"

                    # Get or generate current hash
                    if hasattr(record, 'hash_value') and record.hash_value:
                        current_hash = record.hash_value
                    else:
                        hash_input = f"{part_name}{stage}{timestamp_str}{previous_hash}"
                        current_hash = hashlib.sha256(hash_input.encode()).hexdigest()

                    # Determine transaction type
                    stage_upper = stage.upper() if stage else "TRANSACTION"
                    if i == 0 and not stage:
                        stage_upper = "GENESIS"

                    # Create block data
                    block_data = {
                        'block_number': i + 1,
                        'timestamp': timestamp_str,
                        'data': f"Part: {part_name} | Stage: {stage} | By: {performed_by}",
                        'hash': current_hash,
                        'previous_hash': previous_hash,
                        'transaction_type': stage_upper,
                        'nonce': i * 100
                    }
                    ledger.append(block_data)
                    print(f"Added block {i+1}: {stage_upper}")

                except Exception as record_error:
                    print(f"ERROR processing record {i}: {str(record_error)}")
                    import traceback
                    traceback.print_exc()
                    # Continue with next record
                    continue

        # Validate chain integrity
        print("Validating blockchain integrity...")
        is_valid = True
        for i in range(1, len(ledger)):
            if ledger[i]['previous_hash'] != ledger[i - 1]['hash']:
                print(f"Validation failed at block {i}")
                print(f"  Block {i} previous_hash: {ledger[i]['previous_hash'][:20]}...")
                print(f"  Block {i-1} hash: {ledger[i-1]['hash'][:20]}...")
                is_valid = False
                break

        print(f"Validation result: {is_valid}")
        print(f"Total blocks: {len(ledger)}")
        print("=" * 50)

        return render_template(
            "blockchain.html",
            ledger=ledger,
            total_blocks=len(ledger),
            is_valid=is_valid
        )

    except Exception as e:
        print("!" * 50)
        print(f"CRITICAL ERROR in blockchain_ledger: {str(e)}")
        import traceback
        traceback.print_exc()
        print("!" * 50)

        # Return error page with details
        return render_template(
            "blockchain.html",
            ledger=[{
                'block_number': 0,
                'timestamp': str(datetime.datetime.now()),
                'data': f'Error: {str(e)}',
                'hash': '0' * 64,
                'previous_hash': '0' * 64,
                'transaction_type': 'ERROR',
                'nonce': 0
            }],
            total_blocks=1,
            is_valid=False
        ), 500


# ---------------- API: VALIDATE BLOCKCHAIN ----------------
@app.route("/api/blockchain/validate")
@login_required
def validate_blockchain():
    try:
        records = Part.query.order_by(Part.id).all()

        is_valid = True
        for i in range(1, len(records)):
            current = records[i]
            previous = records[i - 1]

            # Both must have hash values to validate
            if current.hash_value and previous.hash_value:
                # Recompute the expected hash for the current record
                expected_hash = hashlib.sha256(
                    f"{current.part_name}{current.stage}{current.performed_by}{current.timestamp}{previous.hash_value}".encode()
                ).hexdigest()

                if current.hash_value != expected_hash:
                    is_valid = False
                    break

        return jsonify({
            'valid': is_valid,
            'message': 'âœ… Blockchain is valid & immutable!' if is_valid else 'âŒ Blockchain integrity check failed!',
            'total_blocks': len(records)
        })

    except Exception as e:
        print(f"Validate blockchain error: {e}")
        return jsonify({
            'valid': False,
            'message': f'Error during validation: {str(e)}',
            'total_blocks': 0
        }), 500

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
            print("âœ… SuperAdmin created")

        print(f"âœ… Upload folder: {os.path.abspath(UPLOAD_FOLDER)}")
        print(f"âœ… Allowed extensions: {ALLOWED_EXTENSIONS}")

    # START SERVER
    app.run(debug=True, host='0.0.0.0', port=5000)
