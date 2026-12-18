import base64
import datetime
import io
import os
import re

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request, send_file, session
from database import DatabaseManager

app = Flask(__name__)
secret_key = os.environ.get("VISIONX_SECRET_KEY")
if not secret_key:
    raise RuntimeError(
        "Set VISIONX_SECRET_KEY before starting VisionX. "
        "Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\""
    )
app.secret_key = secret_key
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
)

ATTENDANCE_SESSION = {}
db_mgr = DatabaseManager()


def admin_required():
    return bool(session.get("is_admin"))


def verify_face(target_embedding, registered_db, threshold=0.45):
    if not registered_db or target_embedding is None:
        return None
    best_match = None
    max_similarity = -1.5
    for person in registered_db:
        similarity = float(np.dot(target_embedding, person["encoding"]))
        if similarity > max_similarity:
            max_similarity = similarity
            best_match = person
    if max_similarity >= threshold:
        return best_match
    return None


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/scan", methods=["POST"])
def api_scan():
    data = request.get_json(silent=True)
    if not data or "image" not in data:
        return jsonify({"status": "error", "message": "Missing image payload"}), 400

    try:
        image_data = data["image"].split(",", 1)[1]
        image_bytes = base64.b64decode(image_data, validate=True)
    except (IndexError, ValueError, TypeError):
        return jsonify({"status": "error", "message": "Invalid image payload"}), 400

    detected_faces = db_mgr.analyze_frame(image_bytes)
    if not detected_faces:
        return jsonify({"status": "liveness_challenge", "message": "No face detected. Please face the camera."})

    if "liveness_state" not in session:
        session["liveness_state"] = "LOOK_STRAIGHT"

    primary_face = detected_faces[0]
    nose_ratio = primary_face["nose_ratio"]
    state = session["liveness_state"]

    if state == "LOOK_STRAIGHT":
        if abs(nose_ratio - 0.5) < 0.06:
            session["liveness_state"] = "TURN_LEFT"
            return jsonify({"status": "liveness_challenge", "message": "Step 1 passed. Turn your head slightly LEFT."})
        return jsonify({"status": "liveness_challenge", "message": "Please look straight at the camera."})

    if state == "TURN_LEFT":
        if nose_ratio > 0.55:
            session["liveness_state"] = "TURN_RIGHT"
            return jsonify({"status": "liveness_challenge", "message": "Step 2 passed. Turn your head slightly RIGHT."})
        return jsonify({"status": "liveness_challenge", "message": "Please turn your head slightly LEFT."})

    if state == "TURN_RIGHT":
        if nose_ratio < 0.45:
            session["liveness_state"] = "PASSED"
        else:
            return jsonify({"status": "liveness_challenge", "message": "Please turn your head slightly RIGHT."})

    if session.get("liveness_state") == "PASSED":
        known_faces = db_mgr.load_embeddings()
        match = verify_face(primary_face["embedding"], known_faces)
        session["liveness_state"] = "LOOK_STRAIGHT"

        if match:
            code = match["student_code"]
            name = match["name"]
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if code not in ATTENDANCE_SESSION:
                ATTENDANCE_SESSION[code] = {
                    "student_code": code,
                    "name": name,
                    "timestamp": timestamp,
                    "status": "Present",
                }
            return jsonify({
                "status": "success",
                "names": [name],
                "all_logs": list(ATTENDANCE_SESSION.values()),
            })
        return jsonify({"status": "unknown", "message": "Unknown face signature."})

    return jsonify({"status": "liveness_challenge", "message": "Follow the head movement instructions."})


@app.route("/api/logs", methods=["GET"])
def api_logs():
    if not admin_required():
        return jsonify({"status": "unauthorized"}), 403
    return jsonify(list(ATTENDANCE_SESSION.values()))


@app.route("/login", methods=["POST"])
def login():
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    if username and password and db_mgr.verify_admin(username, password):
        session.clear()
        session["is_admin"] = True
        session["admin_username"] = username
        return jsonify({"status": "success"})
    return jsonify({"status": "error", "message": "Invalid credentials"}), 401


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"status": "success"})


@app.route("/admin/update-credentials", methods=["POST"])
def update_admin_creds():
    if not admin_required():
        return jsonify({"status": "unauthorized"}), 403
    current_user = session.get("admin_username")
    new_user = request.form.get("new_username", "").strip()
    new_pass = request.form.get("new_password", "")
    if not new_user or len(new_user) > 64 or len(new_pass) < 12:
        return jsonify({
            "status": "error",
            "message": "Username is required (max 64 characters) and password must be at least 12 characters.",
        }), 400
    success, msg = db_mgr.update_admin(current_user, new_user, new_pass)
    if success:
        session["admin_username"] = new_user
    return jsonify({"status": "success" if success else "error", "message": msg})


@app.route("/admin/students", methods=["GET", "POST", "DELETE"])
def manage_students():
    if not admin_required():
        return jsonify({"status": "unauthorized"}), 403

    if request.method == "GET":
        students = db_mgr.load_embeddings()
        cleaned = [
            {"student_code": s["student_code"], "name": s["name"], "image": s["image"]}
            for s in students
        ]
        return jsonify(cleaned)

    if request.method == "POST":
        code = request.form.get("student_code", "").strip()
        name = request.form.get("full_name", "").strip()
        photo = request.files.get("photo")
        if not code or not name or not photo:
            return jsonify({"status": "error", "message": "Missing input entries"}), 400
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", code):
            return jsonify({
                "status": "error",
                "message": "Student code may contain only letters, numbers, underscores, and hyphens (max 32).",
            }), 400
        if len(name) > 120:
            return jsonify({"status": "error", "message": "Student name is too long."}), 400
        success, msg = db_mgr.register_student(code, name, photo.read())
        return jsonify({"status": "success" if success else "error", "message": msg})

    code = request.args.get("student_code", "")
    if code:
        db_mgr.delete_student(code)
        return jsonify({"status": "success"})
    return jsonify({"status": "error", "message": "Missing student_code"}), 400


@app.route("/admin/export/<file_format>", methods=["GET"])
def export_reports(file_format):
    if not admin_required():
        return jsonify({"status": "unauthorized"}), 403
    if not ATTENDANCE_SESSION:
        return "No attendance records found.", 400

    df = pd.DataFrame(list(ATTENDANCE_SESSION.values()))
    if file_format == "csv":
        output = io.BytesIO()
        df.to_csv(output, index=False, encoding="utf-8-sig")
        output.seek(0)
        return send_file(output, mimetype="text/csv", as_attachment=True, download_name="attendance_report.csv")
    if file_format == "excel":
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Attendance Summary")
        output.seek(0)
        return send_file(
            output,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name="attendance_report.xlsx",
        )
    return "Unsupported format.", 400


@app.route("/admin/clear-session", methods=["GET", "POST"])
def clear_session():
    global ATTENDANCE_SESSION
    if not admin_required():
        return jsonify({"status": "unauthorized"}), 403
    if request.method == "GET":
        return (
            "<!doctype html><title>Confirm clear</title>"
            "<h2>Clear active attendance logs?</h2>"
            "<form method='post'><button type='submit'>Confirm clear logs</button></form>"
            "<p><a href='/'>Cancel</a></p>"
        )
    ATTENDANCE_SESSION = {}
    return jsonify({"status": "success"})


if __name__ == "__main__":
    # Local development only. Use a production WSGI server for deployment.
    app.run(host="127.0.0.1", port=5000, debug=False)
