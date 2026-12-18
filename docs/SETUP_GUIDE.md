# VisionX setup guide

## Requirements
- Python 3.10 or 3.11
- Webcam
- Dependencies from `requirements.txt`
- Internet access for the initial InsightFace model download

## Install
```bash
python -m venv .venv
```
Activate with `.venv\\Scripts\\Activate.ps1` on Windows PowerShell or `source .venv/bin/activate` on macOS/Linux, then run:
```bash
pip install -r requirements.txt
```

## Private configuration
Set `VISIONX_SECRET_KEY`, `VISIONX_ADMIN_USERNAME`, and `VISIONX_ADMIN_PASSWORD` before the first run. Generate a random key:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```
The administrator password must be at least 12 characters. There is no default login. Never commit secrets.

## Run
```bash
python app.py
```
Open http://127.0.0.1:5000. The first run creates `attendance.db` and initializes the administrator if credentials are configured and the admin table is empty. InsightFace may download `buffalo_sc` model files on first use.

## Privacy and limitations
Keep `attendance.db` and `static/students/` private; they may contain biometric data and personal information. Do not upload real student records, face images, embeddings, or attendance exports. Attendance logs are in memory and are cleared when the process stops. The head-turn check is a basic heuristic, not robust liveness detection. This is an educational prototype, not a production identity system.
