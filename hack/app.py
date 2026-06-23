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

    current_user = session.get("user", "unknown")
    data_string = part_name + stage + current_user + timestamp + previous_hash
    hash_value = generate_hash(data_string)

    filename = None

    if uploaded_file and hasattr(uploaded_file, 'filename') and uploaded_file.filename != "":
        if allowed_file(uploaded_file.filename):
            # Create unique filename to avoid conflicts
            unique_name = str(uuid.uuid4()) + "_" + secure_filename(uploaded_file.filename)
            file_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
            uploaded_file.save(file_path)
            filename = unique_name
            print(f"File saved: {file_path}")
        else:
            print(f"File type not allowed: {uploaded_file.filename}")
            return None

    new_record = Part(
        part_name=part_name,
        stage=stage,
        performed_by=current_user,
        updated_by=current_user,
        timestamp=timestamp,
        hash_value=hash_value,
        file_name=filename
    )

    db.session.add(new_record)
    db.session.commit()
    print(f"Record added to database with file: {filename}")
    return filename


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
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        mobile = request.form.get("mobile")
        if mobile:
            print("OTP sent to:", mobile)
            return "OTP Sent Successfully"
    return render_template("forgot_password_mobile.html")

@app.route('/send-otp', methods=['POST'])
def send_otp():
    phone = request.form.get('phone')
    if not phone or not phone.isdigit() or len(phone) != 10:
        return jsonify({'status': 'error', 'message': 'Invalid phone number'}), 400
    
    otp = str(random.randint(100000, 999999))
    session['otp'] = otp
    session['otp_phone'] = phone

    API_KEY = "YOUR_FAST2SMS_API_KEY"   # ← paste your key here
    try:
        r = requests.get(
            f"https://www.fast2sms.com/dev/bulkV2",
            params={
                'authorization': API_KEY,
                'route': 'otp',
                'variables_values': otp,
                'flash': 0,
                'numbers': phone
            },
            timeout=10
        )
        data = r.json()
        if data.get('return'):
            return jsonify({'status': 'sent'})
        else:
            return jsonify({'status': 'error', 'message': data.get('message', 'SMS failed')}), 500
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


# ---------------- OTP Verification ----------------
@app.route('/verify-otp', methods=['POST'])
def verify_otp():
    entered = request.form.get('otp')
    if entered == session.get('otp'):
        session['otp_verified'] = True
        return jsonify({'status': 'verified'})
    return jsonify({'status': 'invalid'}), 400

# ---------------- Password Reset ----------------
@app.route('/reset-password', methods=['POST'])
def reset_password():
    if not session.get('otp_verified'):
        return jsonify({'status': 'error', 'message': 'OTP not verified'}), 403
    phone = session.get('otp_phone')
    new_password = request.form.get('password')
    # find user by phone and update bcrypt hash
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

    if not all([name, email, password, role]):
        flash("All fields are required.", "error")
        return redirect(url_for("manage_users"))

    existing_user = User.query.filter_by(email=email).first()
    if existing_user:
        flash("Email already registered.", "error")
        return redirect(url_for("manage_users"))

    hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    new_user = User(name=name, email=email, password=hashed_pw, role=role, is_active=True)
    
    db.session.add(new_user)
    db.session.commit()
    flash(f"User {email} created successfully!", "success")
    return redirect(url_for("manage_users"))

# ---------------- CAD ----------------
@app.route("/add_cad", methods=["GET", "POST"])
@login_required
def add_cad():
    role = session.get("role")

    # Role permission
    if role not in ["Engineer", "Admin", "SuperAdmin"]:
        return "Access Denied"

    if request.method == "POST":
        # Debug information
        print("=" * 50)
        print("ADD CAD FORM SUBMITTED")
        print("Form data:", request.form)
        print("Files:", request.files)
        print("Session user:", session.get("user"))
        print("Session role:", session.get("role"))
        
        # Get form data
        part_name = request.form.get("part_name")
        file = request.files.get("cad_file")
        
        print(f"Part name: {part_name}")
        print(f"File: {file}")
        print(f"Filename: {file.filename if file else 'No file'}")

        if not part_name:
            flash("Part name is required", "error")
            return redirect(request.url)

        if not file or file.filename == "":
            flash("No file selected", "error")
            return redirect(request.url)

        # Check if file type is allowed
        if not allowed_file(file.filename):
            flash(f"File type not allowed! Allowed types: {', '.join(ALLOWED_EXTENSIONS)}", "error")
            return redirect(request.url)

        # Add to database with file
        filename = add_part_stage(part_name, "CAD", file)
        
        if filename:
            flash(f"CAD file '{file.filename}' uploaded successfully!", "success")
            print(f"File saved successfully: {filename}")
        else:
            flash("Error uploading file", "error")
            print("Error uploading file")

        return redirect("/cad_page")

    return render_template("add_cad.html")

# ---------------- CAD PAGE ----------------
@app.route("/cad_page")
@login_required
def cad_page():
    role = session.get("role")
    
    # Same role permission
    if role not in ["Engineer", "Admin", "SuperAdmin"]:
        return "Access Denied"
    
    records = Part.query.filter_by(stage="CAD").order_by(Part.id.desc()).all()
    print(f"CAD Page: Found {len(records)} records")
    
    return render_template("cad_page.html", records=records)

# ---------------- BUILD ----------------
@app.route("/add_build", methods=["GET", "POST"])
@login_required
def add_build():
    role = session.get("role")

    if role not in ["Operator", "Admin", "SuperAdmin"]:
        return "<h2 style='color:red;text-align:center;margin-top:50px;'>Access Denied ❌<br>Only Operators can access Build module</h2>"

    if request.method == "POST":
        # Debug information
        print("=" * 50)
        print("ADD BUILD FORM SUBMITTED")
        print("Form data:", request.form)
        print("Files:", request.files)
        print("Session user:", session.get("user"))
        print("Session role:", session.get("role"))
        
        # Get form data
        part_name = request.form.get("part_name")
        file = request.files.get("build_file")
        
        print(f"Part name: {part_name}")
        print(f"File: {file}")
        print(f"Filename: {file.filename if file else 'No file'}")

        if not part_name:
            flash("Part name is required", "error")
            return redirect(request.url)

        if not file or file.filename == "":
            flash("No file selected", "error")
            return redirect(request.url)

        # Check if file type is allowed
        if not allowed_file(file.filename):
            flash(f"File type not allowed! Allowed types: {', '.join(ALLOWED_EXTENSIONS)}", "error")
            return redirect(request.url)

        # Add to database with file
        filename = add_part_stage(part_name, "BUILD", file)
        
        if filename:
            flash(f"BUILD file '{file.filename}' uploaded successfully!", "success")
            print(f"File saved successfully: {filename}")
        else:
            flash("Error uploading file", "error")
            print("Error uploading file")

        return redirect("/build_page")

    return render_template("add_build.html")

@app.route("/build_page")
@login_required
def build_page():
    records = Part.query.filter_by(stage="BUILD").all()
    return render_template("build_page.html", records=records)

# ---------------- INSPECTION ----------------
@app.route("/add_inspection", methods=["GET", "POST"])
@login_required
def add_inspection():
    role = session.get("role")

    if role not in ["Inspector", "Admin", "SuperAdmin"]:
        return "<h2 style='color:red;text-align:center;margin-top:50px;'>Access Denied ❌<br>Only Inspectors can access Inspection module</h2>"

    if request.method == "POST":
        # Debug information
        print("=" * 50)
        print("ADD INSPECTION FORM SUBMITTED")
        print("Form data:", request.form)
        print("Files:", request.files)
        print("Session user:", session.get("user"))
        print("Session role:", session.get("role"))
        
        # Get form data
        part_name = request.form.get("part_name")
        file = request.files.get("inspection_file")
        
        print(f"Part name: {part_name}")
        print(f"File: {file}")
        print(f"Filename: {file.filename if file else 'No file'}")

        if not part_name:
            flash("Part name is required", "error")
            return redirect(request.url)

        if not file or file.filename == "":
            flash("No file selected", "error")
            return redirect(request.url)

        # Check if file type is allowed
        if not allowed_file(file.filename):
            flash(f"File type not allowed! Allowed types: {', '.join(ALLOWED_EXTENSIONS)}", "error")
            return redirect(request.url)

        # Add to database with file
        filename = add_part_stage(part_name, "INSPECTION", file)
        
        if filename:
            flash(f"Inspection file '{file.filename}' uploaded successfully!", "success")
            print(f"File saved successfully: {filename}")
        else:
            flash("Error uploading file", "error")
            print("Error uploading file")

        return redirect("/inspection_page")

    return render_template("add_inspection.html")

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
@role_required("Super Admin,Admin")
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

   
# ---------------- TOGGLE USER STATUS ----------------
@app.route("/toggle_user/<int:user_id>")
@login_required
@role_required("Super Admin,Admin")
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
    upload_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
    file_path = os.path.join(upload_folder, filename)
    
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
    upload_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
    file_path = os.path.join(upload_folder, filename)
    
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
#                 'data': 'TraceForge Genesis Block — Chain Initialized',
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
#             'message': '✅ Blockchain is valid & immutable!' if is_valid else '❌ Blockchain integrity check failed!',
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
                'data': 'TraceForge Genesis Block — Chain Initialized',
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
            'message': '✅ Blockchain is valid & immutable!' if is_valid else '❌ Blockchain integrity check failed!',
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
            print("✅ SuperAdmin created")
        
        print(f"✅ Upload folder: {os.path.abspath(UPLOAD_FOLDER)}")
        print(f"✅ Allowed extensions: {ALLOWED_EXTENSIONS}")

    # START SERVER
    app.run(debug=True, host='0.0.0.0', port=5000)