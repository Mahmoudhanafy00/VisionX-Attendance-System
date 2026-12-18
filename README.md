# VisionX – Face Recognition Attendance System

VisionX is a university team project demonstrating a browser-based attendance workflow using Flask, InsightFace (`buffalo_sc`), OpenCV, SQLite, and a webcam dashboard.

> **Educational prototype only.** The head-turn check is a basic interaction heuristic, not reliable liveness or anti-spoofing detection. The matching threshold has not been formally validated. Do not use this project as the sole basis for consequential identity or attendance decisions.

## Features
- Browser webcam capture and frame submission.
- Face detection and normalized face-embedding extraction with InsightFace.
- Similarity-based matching against registered student embeddings.
- SQLite storage for student profiles, embeddings, and hashed administrator passwords.
- Admin dashboard for student registration/removal and attendance export to CSV/Excel.
- Basic head-movement challenge before identity matching.

## Tech stack
Python 3.10/3.11, Flask, InsightFace, ONNX Runtime (CPU), OpenCV, NumPy, Pandas, SQLite, HTML and JavaScript.

## Project structure
```text
app.py                 Flask routes and attendance workflow
database.py            SQLite access and InsightFace processing
templates/index.html   Browser dashboard and webcam interface
requirements.txt       Python dependencies
docs/SETUP_GUIDE.md    Setup and security notes
```

## Setup
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Configure secrets before first run

There is **no built-in administrator password or Flask secret key**. Set these variables in the same terminal before starting the server.

**Windows PowerShell**
```powershell
$env:VISIONX_SECRET_KEY = (python -c "import secrets; print(secrets.token_hex(32))")
$env:VISIONX_ADMIN_USERNAME = "admin"
$env:VISIONX_ADMIN_PASSWORD = "Choose-A-Unique-Password-Here"
python app.py
```

**macOS/Linux**
```bash
export VISIONX_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export VISIONX_ADMIN_USERNAME="admin"
export VISIONX_ADMIN_PASSWORD="Choose-A-Unique-Password-Here"
python app.py
```

Replace the example password with a unique password of at least 12 characters. The first administrator is created only when the admins table is empty. Passwords are stored as hashes. Keep secrets private and never commit them.

Open http://127.0.0.1:5000. InsightFace may download `buffalo_sc` model files on first use, so internet access is needed for initial setup.

## Data and privacy
- `attendance.db` is created locally and ignored by Git. It can contain student names and biometric face embeddings.
- Registered photos are stored under `static/students/`, which is ignored by Git.
- Never commit real student photos, embeddings, attendance records, database files, credentials, or environment files.
- Obtain appropriate consent and permission before processing biometric data. Use synthetic/demo data in public demonstrations.

## Known limitations
- Attendance events are held in memory and are lost when the Flask process restarts unless exported first.
- The head-turn challenge is not robust liveness detection.
- The similarity threshold is a prototype setting, not a validated biometric operating point.
- The built-in Flask server is for local development only; do not expose it directly to the public internet.
- A real deployment needs a separate security, privacy, and biometric validation review.

## Team project
Developed as a university team project. Individual responsibilities should be described separately and only where confirmed by the contributor.
