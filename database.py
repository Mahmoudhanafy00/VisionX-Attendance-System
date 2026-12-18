import os
import pickle
import sqlite3
from pathlib import Path

import cv2
import numpy as np
from insightface.app import FaceAnalysis
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_NAME = BASE_DIR / "attendance.db"
STORAGE_DIR = BASE_DIR / "static" / "students"


class DatabaseManager:
    def __init__(self):
        self.conn = sqlite3.connect(DB_NAME, check_same_thread=False)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.cursor = self.conn.cursor()
        self.create_tables()

        self.app = FaceAnalysis(
            name="buffalo_sc",
            providers=["CPUExecutionProvider"],
        )
        self.app.prepare(ctx_id=0)
        STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    def create_tables(self):
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_code TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                image_path TEXT
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS embeddings (
                student_id INTEGER PRIMARY KEY,
                embedding BLOB NOT NULL,
                FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
            )
        """)
        self.conn.commit()

        # Seed the first administrator only from private local environment variables.
        self.cursor.execute("SELECT COUNT(*) FROM admins")
        if self.cursor.fetchone()[0] == 0:
            username = os.environ.get("VISIONX_ADMIN_USERNAME")
            password = os.environ.get("VISIONX_ADMIN_PASSWORD")
            if username and password and len(password) >= 12:
                self.cursor.execute(
                    "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                self.conn.commit()

    @staticmethod
    def _decode_image(image_bytes):
        array = np.frombuffer(image_bytes, np.uint8)
        return cv2.imdecode(array, cv2.IMREAD_COLOR)

    def extract_embedding(self, image_bytes):
        image = self._decode_image(image_bytes)
        if image is None:
            return None
        faces = self.app.get(image)
        if not faces:
            return None
        return faces[0].normed_embedding

    def extract_all_embeddings(self, image_bytes):
        image = self._decode_image(image_bytes)
        if image is None:
            return []
        return [face.normed_embedding for face in self.app.get(image)]

    def analyze_frame(self, image_bytes):
        image = self._decode_image(image_bytes)
        if image is None:
            return []

        results = []
        for face in self.app.get(image):
            if face.kps is not None and len(face.kps) >= 5:
                left_mouth_x = face.kps[3][0]
                right_mouth_x = face.kps[4][0]
                nose_x = face.kps[2][0]
                mouth_width = abs(right_mouth_x - left_mouth_x) or 1
                nose_ratio = (nose_x - min(left_mouth_x, right_mouth_x)) / mouth_width
            else:
                nose_ratio = 0.5

            results.append({
                "embedding": face.normed_embedding,
                "nose_ratio": float(nose_ratio),
            })
        return results

    def register_student(self, student_code, full_name, image_bytes, extension=".jpg"):
        embedding = self.extract_embedding(image_bytes)
        if embedding is None:
            return False, "No face detected in the provided image."

        filename = f"{student_code}{extension}"
        file_path = STORAGE_DIR / filename
        try:
            with open(file_path, "wb") as image_file:
                image_file.write(image_bytes)

            self.cursor.execute("""
                INSERT INTO students (student_code, full_name, image_path)
                VALUES (?, ?, ?)
            """, (student_code, full_name, f"static/students/{filename}"))
            student_id = self.cursor.lastrowid

            self.cursor.execute("""
                INSERT INTO embeddings (student_id, embedding)
                VALUES (?, ?)
            """, (student_id, pickle.dumps(embedding)))
            self.conn.commit()
            return True, "Student registered successfully."
        except sqlite3.IntegrityError:
            self.conn.rollback()
            if file_path.exists():
                file_path.unlink()
            return False, "Error: Student code already exists."
        except Exception:
            self.conn.rollback()
            if file_path.exists():
                file_path.unlink()
            raise

    def load_embeddings(self):
        self.cursor.execute("""
            SELECT students.id, students.student_code, students.full_name,
                   embeddings.embedding, students.image_path
            FROM students
            JOIN embeddings ON students.id = embeddings.student_id
        """)
        rows = self.cursor.fetchall()
        return [
            {
                "id": row[0],
                "student_code": row[1],
                "name": row[2],
                "encoding": pickle.loads(row[3]),
                "image": row[4],
            }
            for row in rows
        ]

    def delete_student(self, student_code):
        self.cursor.execute(
            "SELECT image_path FROM students WHERE student_code = ?",
            (student_code,),
        )
        row = self.cursor.fetchone()
        if row and row[0]:
            image_path = (BASE_DIR / row[0]).resolve()
            if image_path.is_relative_to(STORAGE_DIR.resolve()) and image_path.exists():
                image_path.unlink()

        self.cursor.execute(
            "DELETE FROM students WHERE student_code = ?",
            (student_code,),
        )
        self.conn.commit()
        return True

    def update_admin(self, current_username, new_username, new_password):
        if not new_username or not new_password or len(new_password) < 12:
            return False, "Username is required and password must be at least 12 characters."
        try:
            self.cursor.execute("""
                UPDATE admins
                SET username = ?, password_hash = ?
                WHERE username = ?
            """, (new_username, generate_password_hash(new_password), current_username))
            if self.cursor.rowcount != 1:
                self.conn.rollback()
                return False, "Administrator account was not found."
            self.conn.commit()
            return True, "Admin credentials updated."
        except sqlite3.Error:
            self.conn.rollback()
            return False, "Update failed."

    def verify_admin(self, username, password):
        self.cursor.execute(
            "SELECT password_hash FROM admins WHERE username = ?",
            (username,),
        )
        row = self.cursor.fetchone()
        return bool(row and check_password_hash(row[0], password))
