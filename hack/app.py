from flask import Flask, render_template, request, redirect, session
from flask_sqlalchemy import SQLAlchemy
from functools import wraps
import hashlib, os, datetime, bcrypt

# -------------------- CONFIG --------------------

class Config:
    SECRET_KEY = "supersecretkey"
    SQLALCHEMY_DATABASE_URI = "sqlite:///digital_thread.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = "uploads"

# -------------------- SIMPLE BLOCKCHAIN --------------------

class Block:
    def __init__(self, index, timestamp, data, previous_hash):
        self.index = index
        self.timestamp = timestamp
        self.data = data
        self.previous_hash = previous_hash
        self.hash = self.calculate_hash()

    def calculate_hash(self):
        text = str(self.index) + str(self.timestamp) + str(self.data) + str(self.previous_hash)
        return hashlib.sha256(text.encode()).hexdigest()


class Blockchain:
    def __init__(self):
        self.chain = [self.create_genesis_block()]

    def create_genesis_block(self):
        return Block(0, datetime.datetime.now(), "Genesis Block", "0")

    def add_block(self, data):
        prev = self.chain[-1]
        new_block = Block(len(self.chain), datetime.datetime.now(), data, prev.hash)
        self.chain.append(new_block)

    def is_valid(self):
        for i in range(1, len(self.chain)):
            current = self.chain[i]
            previous = self.chain[i - 1]

            if current.hash != current.calculate_hash():
                return False
            if current.previous_hash != previous.hash:
                return False
        return True


blockchain = Blockchain()

# -------------------- APP INIT --------------------

app = Flask(__name__)
app.config.from_object(Config)
db = SQLAlchemy(app)

if not os.path.exists("uploads"):
    os.makedirs("uploads")

# -------------------- DATABASE MODELS --------------------

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.LargeBinary(255))
    role = db.Column(db.String(50))

class DesignFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    part_id = db.Column(db.String(100))
    file_path = db.Column(db.String(255))
    hash_value = db.Column(db.String(255))
    timestamp = db.Column(db.DateTime)

class BuildParameter(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    part_id = db.Column(db.String(100))
    machine_name = db.Column(db.String(100))
    material = db.Column(db.String(100))
    layer_thickness = db.Column(db.Float)
    temperature = db.Column(db.Float)
    parameter_hash = db.Column(db.String(255))

class ProcessLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    part_id = db.Column(db.String(100))
    sensor_file_path = db.Column(db.String(255))
    sensor_hash = db.Column(db.String(255))
    timestamp = db.Column(db.DateTime)

class InspectionReport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    part_id = db.Column(db.String(100))
    inspection_result = db.Column(db.Text)
    approved = db.Column(db.Boolean)
    report_hash = db.Column(db.String(255))

# -------------------- HELPERS --------------------

def generate_hash(data):
    return hashlib.sha256(data).hexdigest()

def role_required(required_role):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):

            if "user" not in session:
                return redirect("/login")

            # STRICT CHECK
            if session.get("role") != required_role:
                return "Access Denied ❌ You are not authorized."

            return f(*args, **kwargs)
        return wrapper
    return decorator

# -------------------- ROUTES --------------------

@app.route("/")
def home():
    return redirect("/login")

# ---------- REGISTER ----------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        role = request.form["role"]

        if User.query.filter_by(email=email).first():
            return "Email already registered!"

        hashed_pw = bcrypt.hashpw(password.encode(), bcrypt.gensalt())

        new_user = User(name=name, email=email, password=hashed_pw, role=role)
        db.session.add(new_user)
        db.session.commit()

        return redirect("/login")

    return render_template("register.html")

# ---------- LOGIN ----------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        user = User.query.filter_by(email=email).first()

        if user and bcrypt.checkpw(password.encode(), user.password):
            session["user"] = user.name
            session["role"] = user.role
            return redirect("/dashboard")
        else:
            return "Invalid Email or Password!"

    return render_template("login.html")

# ---------- DASHBOARD ----------

@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect("/login")

    return render_template("dashboard.html",
                           user=session["user"],
                           role=session["role"])

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

# ---------- ENGINEER ONLY ----------

@app.route("/upload_cad", methods=["GET", "POST"])
@role_required("Engineer")
def upload_cad():
    if request.method == "POST":
        file = request.files["file"]
        part_id = request.form["part_id"]

        data = file.read()
        file_hash = generate_hash(data)

        filepath = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
        file.seek(0)
        file.save(filepath)

        record = DesignFile(
            part_id=part_id,
            file_path=filepath,
            hash_value=file_hash,
            timestamp=datetime.datetime.now()
        )

        db.session.add(record)
        db.session.commit()
        blockchain.add_block(file_hash)

        return "CAD Uploaded Successfully!"

    return render_template("upload_cad.html")

# ---------- OPERATOR ONLY ----------

@app.route("/add_build", methods=["GET", "POST"])
@role_required("Operator")
def add_build():
    if request.method == "POST":
        part_id = request.form["part_id"]
        machine = request.form["machine_name"]
        material = request.form["material"]
        layer = request.form["layer_thickness"]
        temp = request.form["temperature"]

        data_string = part_id + machine + material + layer + temp
        param_hash = generate_hash(data_string.encode())

        record = BuildParameter(
            part_id=part_id,
            machine_name=machine,
            material=material,
            layer_thickness=layer,
            temperature=temp,
            parameter_hash=param_hash
        )

        db.session.add(record)
        db.session.commit()
        blockchain.add_block(param_hash)

        return "Build Parameters Added!"

    return render_template("build_params.html")

@app.route("/upload_sensor", methods=["GET", "POST"])
@role_required("Operator")
def upload_sensor():
    if request.method == "POST":
        file = request.files["file"]
        part_id = request.form["part_id"]

        data = file.read()
        sensor_hash = generate_hash(data)

        filepath = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
        file.seek(0)
        file.save(filepath)

        record = ProcessLog(
            part_id=part_id,
            sensor_file_path=filepath,
            sensor_hash=sensor_hash,
            timestamp=datetime.datetime.now()
        )

        db.session.add(record)
        db.session.commit()
        blockchain.add_block(sensor_hash)

        return "Sensor Uploaded!"

    return render_template("upload_sensor.html")

# ---------- INSPECTOR ONLY ----------

@app.route("/add_inspection", methods=["GET", "POST"])
@role_required("Inspector")
def add_inspection():
    if request.method == "POST":
        part_id = request.form["part_id"]
        result = request.form["inspection_result"]
        approved = True if request.form.get("approved") == "on" else False

        report_hash = generate_hash((part_id + result + str(approved)).encode())

        record = InspectionReport(
            part_id=part_id,
            inspection_result=result,
            approved=approved,
            report_hash=report_hash
        )

        db.session.add(record)
        db.session.commit()
        blockchain.add_block(report_hash)

        return "Inspection Added!"

    return render_template("inspection.html")

# -------------------- MAIN --------------------

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)