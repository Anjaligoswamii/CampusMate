"""Shared database connection, schema setup, and security helpers for CampusMate."""

import os
import re
from contextlib import contextmanager

import bcrypt
import mysql.connector


def _load_db_config() -> dict:
    """Load MySQL configuration from local config.py, Streamlit secrets, or env vars.

    Priority:
    1. Local `config.py` (ignored by Git for local development).
    2. Streamlit Cloud `st.secrets["mysql"]` (for deployed apps).
    3. `CAMPUSMATE_DB_*` environment variables.
    """
    try:
        from config import DB_CONFIG as local_config  # type: ignore

        return dict(local_config)
    except ImportError:
        pass

    try:
        import streamlit as st

        if "mysql" in st.secrets:
            secret_cfg = dict(st.secrets["mysql"])
            if "port" in secret_cfg:
                secret_cfg["port"] = int(secret_cfg["port"])
            return secret_cfg
    except Exception:
        pass

    env_host = os.environ.get("CAMPUSMATE_DB_HOST")
    env_user = os.environ.get("CAMPUSMATE_DB_USER")
    if env_host or env_user:
        return {
            "host": env_host or "localhost",
            "port": int(os.environ.get("CAMPUSMATE_DB_PORT", "3306")),
            "user": env_user or "",
            "password": os.environ.get("CAMPUSMATE_DB_PASSWORD", ""),
            "database": os.environ.get("CAMPUSMATE_DB_NAME", "campusmate_db"),
        }

    raise RuntimeError(
        "Database configuration not found. Copy config.example.py to config.py "
        "for local development, or configure [mysql] in Streamlit secrets / "
        "CAMPUSMATE_DB_* environment variables."
    )


def get_db_config() -> dict:
    """Return active MySQL configuration dictionary."""
    return _load_db_config()

# Shared option lists used across the app
BRANCHES = ["CSE", "IT", "ECE", "ME", "Civil", "Other"]
SEMESTERS = [
    "1st Semester",
    "2nd Semester",
    "3rd Semester",
    "4th Semester",
    "5th Semester",
    "6th Semester",
    "7th Semester",
    "8th Semester",
]
NOTICE_CATEGORIES = ["General", "Academic", "Exam", "Event", "Holiday"]
NOTICE_AUDIENCES = ["All", "Students", "Teachers"]

# Upload settings for student assignment submissions
UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
ALLOWED_UPLOAD_EXTENSIONS = {"pdf", "doc", "docx", "txt", "zip", "png", "jpg", "jpeg", "py"}
MAX_UPLOAD_MB = 5

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def create_connection():
    """Open and return a new MySQL connection using active config."""
    return mysql.connector.connect(**get_db_config())


@contextmanager
def get_db_cursor(dictionary=False, commit=False):
    """Context manager that safely opens and closes a MySQL connection and cursor."""
    conn = None
    cursor = None
    try:
        conn = create_connection()
        cursor = conn.cursor(dictionary=dictionary)
        yield cursor
        if commit:
            conn.commit()
    except Exception:
        if conn and conn.is_connected() and commit:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


def init_extra_tables():
    """Create new CampusMate feature tables if they do not exist yet.

    Important: This never modifies or deletes existing `users` or `attendance` tables.
    """
    statements = [
        """
        CREATE TABLE IF NOT EXISTS assignments (
            id INT NOT NULL AUTO_INCREMENT,
            title VARCHAR(150) NOT NULL,
            description TEXT,
            subject VARCHAR(100) NOT NULL,
            branch VARCHAR(50) NOT NULL DEFAULT 'All',
            semester VARCHAR(30) NOT NULL DEFAULT 'All',
            due_date DATE NOT NULL,
            teacher_id INT NOT NULL,
            created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id),
            KEY idx_assignments_teacher (teacher_id),
            CONSTRAINT fk_assignments_teacher FOREIGN KEY (teacher_id) REFERENCES users(id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS assignment_submissions (
            id INT NOT NULL AUTO_INCREMENT,
            assignment_id INT NOT NULL,
            student_id INT NOT NULL,
            submission_text TEXT,
            file_name VARCHAR(255) DEFAULT NULL,
            file_path VARCHAR(255) DEFAULT NULL,
            status ENUM('Submitted', 'Reviewed') NOT NULL DEFAULT 'Submitted',
            grade VARCHAR(20) DEFAULT NULL,
            feedback TEXT DEFAULT NULL,
            submitted_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (id),
            UNIQUE KEY unique_student_assignment (assignment_id, student_id),
            KEY idx_submissions_student (student_id),
            CONSTRAINT fk_submissions_assignment FOREIGN KEY (assignment_id) REFERENCES assignments(id),
            CONSTRAINT fk_submissions_student FOREIGN KEY (student_id) REFERENCES users(id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS notices (
            id INT NOT NULL AUTO_INCREMENT,
            title VARCHAR(150) NOT NULL,
            content TEXT NOT NULL,
            category ENUM('General', 'Academic', 'Exam', 'Event', 'Holiday') NOT NULL DEFAULT 'General',
            audience ENUM('All', 'Students', 'Teachers') NOT NULL DEFAULT 'All',
            posted_by INT NOT NULL,
            created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id),
            KEY idx_notices_posted_by (posted_by),
            CONSTRAINT fk_notices_user FOREIGN KEY (posted_by) REFERENCES users(id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """,
    ]

    with get_db_cursor(commit=True) as cursor:
        for sql in statements:
            cursor.execute(sql)


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password securely using bcrypt."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Safely verify a plain-text password against a stored bcrypt hash."""
    if not plain_password or not stored_hash:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), stored_hash.encode("utf-8"))
    except ValueError:
        return False


def is_valid_email(email: str) -> bool:
    """Return True if the email looks like a valid address."""
    return bool(_EMAIL_PATTERN.match(email.strip()))


if __name__ == "__main__":
    conn = None
    try:
        conn = create_connection()
        if conn.is_connected():
            print("CampusMate Database Connected Successfully!")
    except mysql.connector.Error as error:
        print("Database Connection Failed:", error)
    finally:
        if conn and conn.is_connected():
            conn.close()