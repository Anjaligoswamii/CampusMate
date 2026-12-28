"""CampusMate - College Management System built with Python, Streamlit, and MySQL.

Roles supported:
- Admin: Manage teachers, view students/teachers, monitor attendance & assignments, manage notices.
- Teacher: Mark/update attendance, view attendance records, create & grade assignments, post notices.
- Student: Register/login, view attendance & summary, view & submit assignments, read notices.
"""

import html
import os
import re
import uuid
from datetime import date

import mysql.connector
import pandas as pd
import streamlit as st

from db import (
    ALLOWED_UPLOAD_EXTENSIONS,
    BRANCHES,
    MAX_UPLOAD_MB,
    NOTICE_AUDIENCES,
    NOTICE_CATEGORIES,
    SEMESTERS,
    UPLOAD_DIR,
    get_db_cursor,
    hash_password,
    init_extra_tables,
    is_valid_email,
    verify_password,
)

# ---------------------------------------------------------------------------
# Page Setup & Styling
# ---------------------------------------------------------------------------
st.set_page_config(page_title="CampusMate", page_icon="🎓", layout="wide")

st.markdown(
    """
    <style>
        .campus-banner {
            padding: 1rem 1.25rem;
            border-radius: 0.75rem;
            background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%);
            color: #ffffff;
            margin-bottom: 1.25rem;
        }
        .campus-banner h2 {
            margin: 0;
            font-size: 1.6rem;
            font-weight: 700;
            color: #ffffff;
        }
        .campus-banner p {
            margin: 0.25rem 0 0 0;
            font-size: 0.95rem;
            opacity: 0.92;
            color: #e0e7ff;
        }
        .notice-card {
            padding: 0.9rem 1.1rem;
            border-radius: 0.6rem;
            border-left: 4px solid #2563eb;
            background-color: rgba(37, 99, 235, 0.06);
            margin-bottom: 0.75rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def init_session_state():
    """Set default session keys when a user first opens the app."""
    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False
    if "user" not in st.session_state:
        st.session_state.user = None
    if "db_ready" not in st.session_state:
        st.session_state.db_ready = False


def ensure_tables_exist():
    """Create new feature tables (assignments, submissions, notices) once per session."""
    if st.session_state.db_ready:
        return True
    try:
        init_extra_tables()
        st.session_state.db_ready = True
        return True
    except mysql.connector.Error as error:
        st.error(f"Could not connect to MySQL or create feature tables: {error}")
        st.info("Check that MySQL Server is running and credentials in `config.py` are correct.")
        return False


def show_banner(title: str, subtitle: str):
    """Render a clean header banner."""
    st.markdown(
        f"""
        <div class="campus-banner">
            <h2>{html.escape(str(title))}</h2>
            <p>{html.escape(str(subtitle))}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def save_uploaded_file(uploaded_file):
    """Validate and safely save an uploaded assignment file inside uploads/.

    Returns (original_name, stored_filename) or raises ValueError on invalid file.
    """
    original_name = os.path.basename(uploaded_file.name).strip()
    ext = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_UPLOAD_EXTENSIONS))
        raise ValueError(f"Unsupported file type '.{ext}'. Allowed types: {allowed}")

    file_bytes = uploaded_file.getvalue()
    max_bytes = MAX_UPLOAD_MB * 1024 * 1024
    if len(file_bytes) > max_bytes:
        raise ValueError(f"File is too large. Maximum allowed size is {MAX_UPLOAD_MB} MB.")

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    safe_base = re.sub(r"[^A-Za-z0-9._-]", "_", original_name)
    stored_filename = f"{uuid.uuid4().hex}_{safe_base}"
    target_path = os.path.join(UPLOAD_DIR, stored_filename)

    with open(target_path, "wb") as f:
        f.write(file_bytes)

    return original_name, stored_filename


def get_safe_upload_path(stored_filename: str):
    """Return a verified local path inside UPLOAD_DIR, or None if missing/invalid."""
    if not stored_filename:
        return None
    upload_root = os.path.realpath(UPLOAD_DIR)
    candidate = os.path.realpath(os.path.join(upload_root, os.path.basename(stored_filename)))
    if not candidate.startswith(upload_root + os.sep):
        return None
    if not os.path.isfile(candidate):
        return None
    return candidate


def render_notice_card(notice: dict):
    """Display a single notice cleanly."""
    created = notice["created_at"].strftime("%d %b %Y, %I:%M %p") if notice.get("created_at") else ""
    safe_title = html.escape(str(notice["title"]))
    safe_cat = html.escape(str(notice["category"]))
    safe_aud = html.escape(str(notice["audience"]))
    safe_author = html.escape(str(notice["author_name"]))
    safe_created = html.escape(created)
    st.markdown(
        f"""
        <div class="notice-card">
            <strong>{safe_title}</strong><br/>
            <small>Category: {safe_cat} &nbsp;|&nbsp; Audience: {safe_aud} &nbsp;|&nbsp; Posted by: {safe_author} &nbsp;|&nbsp; {safe_created}</small>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.write(notice["content"])


# ---------------------------------------------------------------------------
# Authentication Pages
# ---------------------------------------------------------------------------
def render_login_page():
    show_banner("🎓 CampusMate", "College Management System — Sign in to continue")
    st.subheader("🔐 Login")

    col_form, col_info = st.columns([1.2, 1])
    with col_form:
        with st.form("login_form"):
            email = st.text_input("Email Address")
            password = st.text_input("Password", type="password")
            submit = st.form_submit_button("Login", width="stretch", type="primary")

        if submit:
            clean_email = email.strip().lower()
            if not clean_email or not password:
                st.error("Please enter both email and password.")
                return
            try:
                with get_db_cursor(dictionary=True) as cursor:
                    cursor.execute(
                        """
                        SELECT id, full_name, email, password_hash, role,
                               college_name, branch, semester
                        FROM users
                        WHERE email = %s
                        """,
                        (clean_email,),
                    )
                    user = cursor.fetchone()

                if user and verify_password(password, user["password_hash"]):
                    # Never store password_hash in session state
                    safe_user = {k: v for k, v in user.items() if k != "password_hash"}
                    st.session_state.logged_in = True
                    st.session_state.user = safe_user
                    st.rerun()
                else:
                    st.error("Invalid email or password.")
            except mysql.connector.Error as error:
                st.error(f"Database Error: {error}")

    with col_info:
        st.info(
            "**Welcome to CampusMate!**\n\n"
            "- **Students:** View attendance, submit assignments, and check notices.\n"
            "- **Teachers:** Mark attendance, manage assignments, and post notices.\n"
            "- **Admin:** Manage teachers, monitor records, and publish campus notices.\n\n"
            "New student? Choose **Student Registration** in the sidebar."
        )


def render_registration_page():
    show_banner("🎓 CampusMate", "Create your Student account")
    st.subheader("📝 Student Registration")

    with st.form("student_register_form"):
        col1, col2 = st.columns(2)
        with col1:
            name = st.text_input("Full Name")
            email = st.text_input("Email Address")
            college = st.text_input("College Name")
        with col2:
            password = st.text_input("Password (min 8 characters)", type="password")
            confirm_password = st.text_input("Confirm Password", type="password")
            branch = st.selectbox("Branch", BRANCHES)
            semester = st.selectbox("Semester", SEMESTERS)

        submit = st.form_submit_button("Register Account", width="stretch", type="primary")

    if submit:
        clean_name = name.strip()
        clean_email = email.strip().lower()
        clean_college = college.strip()

        if not all([clean_name, clean_email, password, confirm_password, clean_college]):
            st.error("Please fill in all fields.")
        elif not is_valid_email(clean_email):
            st.error("Please enter a valid email address.")
        elif len(password) < 8:
            st.error("Password must be at least 8 characters long.")
        elif password != confirm_password:
            st.error("Passwords do not match.")
        else:
            try:
                hashed = hash_password(password)
                with get_db_cursor(commit=True) as cursor:
                    cursor.execute(
                        """
                        INSERT INTO users
                            (full_name, email, password_hash, role, college_name, branch, semester)
                        VALUES (%s, %s, %s, 'Student', %s, %s, %s)
                        """,
                        (clean_name, clean_email, hashed, clean_college, branch, semester),
                    )
                st.success("Registration successful! Select 'Login' in the sidebar to sign in.")
            except mysql.connector.IntegrityError:
                st.error("This email is already registered.")
            except mysql.connector.Error as error:
                st.error(f"Database Error: {error}")


# ---------------------------------------------------------------------------
# Shared Notice Board Renderer
# ---------------------------------------------------------------------------
def render_notice_board(user: dict, can_post: bool = False):
    st.subheader("📢 Notice Board")

    if can_post:
        with st.expander("➕ Post a New Notice", expanded=False):
            with st.form("post_notice_form", clear_on_submit=True):
                title = st.text_input("Notice Title")
                col1, col2 = st.columns(2)
                with col1:
                    category = st.selectbox("Category", NOTICE_CATEGORIES)
                with col2:
                    audience = st.selectbox("Audience", NOTICE_AUDIENCES)
                content = st.text_area("Notice Details", height=120)
                posted = st.form_submit_button("Publish Notice", type="primary")

            if posted:
                if not title.strip() or not content.strip():
                    st.error("Please enter both a title and notice details.")
                else:
                    try:
                        with get_db_cursor(commit=True) as cursor:
                            cursor.execute(
                                """
                                INSERT INTO notices (title, content, category, audience, posted_by)
                                VALUES (%s, %s, %s, %s, %s)
                                """,
                                (title.strip(), content.strip(), category, audience, user["id"]),
                            )
                        st.success("Notice published!")
                        st.rerun()
                    except mysql.connector.Error as error:
                        st.error(f"Database Error: {error}")

    # Filters
    fcol1, fcol2 = st.columns(2)
    with fcol1:
        selected_cat = st.selectbox("Filter by Category", ["All"] + NOTICE_CATEGORIES, key="notice_cat_filter")
    with fcol2:
        if user["role"] == "Admin":
            selected_aud = st.selectbox("Filter by Audience", ["All"] + NOTICE_AUDIENCES, key="notice_aud_filter")
        else:
            selected_aud = "All"

    try:
        query = """
            SELECT n.id, n.title, n.content, n.category, n.audience,
                   n.posted_by, n.created_at, u.full_name AS author_name
            FROM notices n
            JOIN users u ON n.posted_by = u.id
            WHERE 1=1
        """
        params = []

        if user["role"] == "Student":
            query += " AND n.audience IN ('All', 'Students')"
        elif user["role"] == "Teacher":
            query += " AND (n.audience IN ('All', 'Teachers') OR n.posted_by = %s)"
            params.append(user["id"])
        elif selected_aud != "All":
            query += " AND n.audience = %s"
            params.append(selected_aud)

        if selected_cat != "All":
            query += " AND n.category = %s"
            params.append(selected_cat)

        query += " ORDER BY n.created_at DESC"

        with get_db_cursor(dictionary=True) as cursor:
            cursor.execute(query, tuple(params))
            notices = cursor.fetchall()

        if not notices:
            st.info("No notices found.")
            return

        for notice in notices:
            with st.container(border=True):
                render_notice_card(notice)
                can_delete = user["role"] == "Admin" or notice["posted_by"] == user["id"]
                if can_delete:
                    with st.expander("Manage Notice"):
                        if st.button("🗑️ Delete Notice", key=f"del_notice_{notice['id']}"):
                            with get_db_cursor(commit=True) as cursor:
                                cursor.execute("DELETE FROM notices WHERE id = %s", (notice["id"],))
                            st.success("Notice deleted.")
                            st.rerun()
    except mysql.connector.Error as error:
        st.error(f"Database Error: {error}")


# ---------------------------------------------------------------------------
# Admin Dashboard Pages
# ---------------------------------------------------------------------------
def render_admin_dashboard(user: dict, page: str):
    if page == "Overview":
        show_banner("🛡️ Admin Dashboard", f"Welcome back, {user['full_name']}")
        try:
            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'Student'")
                total_students = cursor.fetchone()["c"]
                cursor.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'Teacher'")
                total_teachers = cursor.fetchone()["c"]
                cursor.execute("SELECT COUNT(*) AS c FROM assignments")
                total_assignments = cursor.fetchone()["c"]
                cursor.execute("SELECT COUNT(*) AS c FROM notices")
                total_notices = cursor.fetchone()["c"]
                cursor.execute(
                    """
                    SELECT n.title, n.content, n.category, n.audience,
                           n.created_at, u.full_name AS author_name
                    FROM notices n
                    JOIN users u ON n.posted_by = u.id
                    ORDER BY n.created_at DESC
                    LIMIT 3
                    """
                )
                recent_notices = cursor.fetchall()

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total Students", total_students)
            c2.metric("Total Teachers", total_teachers)
            c3.metric("Assignments", total_assignments)
            c4.metric("Notices", total_notices)

            st.subheader("Recent Notices")
            if recent_notices:
                for n in recent_notices:
                    with st.container(border=True):
                        render_notice_card(n)
            else:
                st.info("No notices posted yet.")
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "Students":
        st.subheader("👨‍🎓 All Students")
        c1, c2, c3 = st.columns([2, 1, 1])
        with c1:
            search = st.text_input("Search by name, email, or college")
        with c2:
            branch_filter = st.selectbox("Branch", ["All"] + BRANCHES)
        with c3:
            sem_filter = st.selectbox("Semester", ["All"] + SEMESTERS)

        try:
            query = """
                SELECT id, full_name, email, college_name, branch, semester, created_at
                FROM users
                WHERE role = 'Student'
            """
            params = []
            if search.strip():
                like = f"%{search.strip()}%"
                query += " AND (full_name LIKE %s OR email LIKE %s OR college_name LIKE %s)"
                params.extend([like, like, like])
            if branch_filter != "All":
                query += " AND branch = %s"
                params.append(branch_filter)
            if sem_filter != "All":
                query += " AND semester = %s"
                params.append(sem_filter)
            query += " ORDER BY full_name"

            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute(query, tuple(params))
                students = cursor.fetchall()

            st.metric("Matching Students", len(students))
            if students:
                df = pd.DataFrame(students).rename(
                    columns={
                        "id": "ID",
                        "full_name": "Full Name",
                        "email": "Email",
                        "college_name": "College",
                        "branch": "Branch",
                        "semester": "Semester",
                        "created_at": "Registered On",
                    }
                )
                st.dataframe(df, width="stretch", hide_index=True)
            else:
                st.info("No students match your filters.")
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "Teachers":
        st.subheader("👩‍🏫 Teacher Management")
        with st.expander("➕ Create New Teacher Account", expanded=True):
            with st.form("create_teacher_form", clear_on_submit=True):
                col1, col2 = st.columns(2)
                with col1:
                    name = st.text_input("Teacher Full Name")
                    email = st.text_input("Teacher Email")
                    college = st.text_input("Department / College (optional)")
                with col2:
                    password = st.text_input("Password (min 8 characters)", type="password")
                    confirm = st.text_input("Confirm Password", type="password")
                    branch = st.selectbox("Primary Branch (optional)", ["Not Specified"] + BRANCHES)
                create_btn = st.form_submit_button("Create Teacher Account", type="primary")

            if create_btn:
                clean_name = name.strip()
                clean_email = email.strip().lower()
                if not all([clean_name, clean_email, password, confirm]):
                    st.error("Please fill in name, email, and password.")
                elif not is_valid_email(clean_email):
                    st.error("Please enter a valid email address.")
                elif len(password) < 8:
                    st.error("Password must be at least 8 characters long.")
                elif password != confirm:
                    st.error("Passwords do not match.")
                else:
                    try:
                        hashed = hash_password(password)
                        branch_val = None if branch == "Not Specified" else branch
                        college_val = college.strip() or None
                        with get_db_cursor(commit=True) as cursor:
                            cursor.execute(
                                """
                                INSERT INTO users
                                    (full_name, email, password_hash, role, college_name, branch)
                                VALUES (%s, %s, %s, 'Teacher', %s, %s)
                                """,
                                (clean_name, clean_email, hashed, college_val, branch_val),
                            )
                        st.success(f"Teacher account created for {clean_name}!")
                    except mysql.connector.IntegrityError:
                        st.error("This email is already registered.")
                    except mysql.connector.Error as error:
                        st.error(f"Database Error: {error}")

        st.subheader("All Teachers")
        t_search = st.text_input("Search teachers by name or email")
        try:
            query = """
                SELECT id, full_name, email, college_name, branch, created_at
                FROM users
                WHERE role = 'Teacher'
            """
            params = []
            if t_search.strip():
                like = f"%{t_search.strip()}%"
                query += " AND (full_name LIKE %s OR email LIKE %s)"
                params.extend([like, like])
            query += " ORDER BY full_name"

            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute(query, tuple(params))
                teachers = cursor.fetchall()

            st.metric("Total Teachers", len(teachers))
            if teachers:
                df = pd.DataFrame(teachers).rename(
                    columns={
                        "id": "ID",
                        "full_name": "Full Name",
                        "email": "Email",
                        "college_name": "Department / College",
                        "branch": "Branch",
                        "created_at": "Created On",
                    }
                )
                st.dataframe(df, width="stretch", hide_index=True)
            else:
                st.info("No teachers found.")
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "Attendance Overview":
        st.subheader("📅 Attendance Overview")
        try:
            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute(
                    """
                    SELECT
                        s.full_name AS student_name,
                        s.email AS student_email,
                        s.branch,
                        s.semester,
                        COUNT(a.id) AS total_classes,
                        SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present_count,
                        SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent_count
                    FROM users s
                    LEFT JOIN attendance a ON a.student_id = s.id
                    WHERE s.role = 'Student'
                    GROUP BY s.id, s.full_name, s.email, s.branch, s.semester
                    ORDER BY s.full_name
                    """
                )
                summary = cursor.fetchall()

                cursor.execute(
                    """
                    SELECT a.attendance_date, s.full_name AS student_name,
                           t.full_name AS teacher_name, a.status
                    FROM attendance a
                    JOIN users s ON a.student_id = s.id
                    JOIN users t ON a.teacher_id = t.id
                    ORDER BY a.attendance_date DESC, s.full_name
                    LIMIT 200
                    """
                )
                records = cursor.fetchall()

            tab1, tab2 = st.tabs(["Student Summary", "Recent Records"])
            with tab1:
                if summary:
                    df = pd.DataFrame(summary)
                    df["total_classes"] = df["total_classes"].fillna(0).astype(int)
                    df["present_count"] = df["present_count"].fillna(0).astype(int)
                    df["absent_count"] = df["absent_count"].fillna(0).astype(int)
                    df["attendance_pct"] = df.apply(
                        lambda r: round((r["present_count"] / r["total_classes"]) * 100, 1)
                        if r["total_classes"] > 0
                        else 0.0,
                        axis=1,
                    )
                    df = df.rename(
                        columns={
                            "student_name": "Student",
                            "student_email": "Email",
                            "branch": "Branch",
                            "semester": "Semester",
                            "total_classes": "Total",
                            "present_count": "Present",
                            "absent_count": "Absent",
                            "attendance_pct": "Attendance %",
                        }
                    )
                    st.dataframe(df, width="stretch", hide_index=True)
                else:
                    st.info("No students registered yet.")
            with tab2:
                if records:
                    df = pd.DataFrame(records).rename(
                        columns={
                            "attendance_date": "Date",
                            "student_name": "Student",
                            "teacher_name": "Marked By",
                            "status": "Status",
                        }
                    )
                    st.dataframe(df, width="stretch", hide_index=True)
                else:
                    st.info("No attendance records yet.")
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "Assignments":
        st.subheader("📚 All Assignments Overview")
        try:
            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute(
                    """
                    SELECT a.id, a.title, a.subject, a.branch, a.semester, a.due_date,
                           u.full_name AS teacher_name,
                           COUNT(s.id) AS submission_count
                    FROM assignments a
                    JOIN users u ON a.teacher_id = u.id
                    LEFT JOIN assignment_submissions s ON s.assignment_id = a.id
                    GROUP BY a.id, a.title, a.subject, a.branch, a.semester, a.due_date, u.full_name
                    ORDER BY a.due_date DESC
                    """
                )
                rows = cursor.fetchall()

            if rows:
                df = pd.DataFrame(rows).rename(
                    columns={
                        "id": "ID",
                        "title": "Title",
                        "subject": "Subject",
                        "branch": "Branch",
                        "semester": "Semester",
                        "due_date": "Due Date",
                        "teacher_name": "Teacher",
                        "submission_count": "Submissions",
                    }
                )
                st.dataframe(df, width="stretch", hide_index=True)
            else:
                st.info("No assignments have been created yet.")
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "Notice Board":
        render_notice_board(user, can_post=True)


# ---------------------------------------------------------------------------
# Teacher Dashboard Pages
# ---------------------------------------------------------------------------
def render_teacher_dashboard(user: dict, page: str):
    if page == "Dashboard":
        show_banner("👩‍🏫 Teacher Dashboard", f"Welcome back, {user['full_name']}")
        try:
            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'Student'")
                total_students = cursor.fetchone()["c"]
                cursor.execute(
                    "SELECT COUNT(*) AS c FROM assignments WHERE teacher_id = %s",
                    (user["id"],),
                )
                my_assignments = cursor.fetchone()["c"]
                cursor.execute(
                    """
                    SELECT COUNT(*) AS c
                    FROM assignment_submissions s
                    JOIN assignments a ON s.assignment_id = a.id
                    WHERE a.teacher_id = %s AND s.status = 'Submitted'
                    """,
                    (user["id"],),
                )
                pending_reviews = cursor.fetchone()["c"]
                cursor.execute(
                    """
                    SELECT n.title, n.content, n.category, n.audience,
                           n.created_at, u.full_name AS author_name
                    FROM notices n
                    JOIN users u ON n.posted_by = u.id
                    WHERE n.audience IN ('All', 'Teachers') OR n.posted_by = %s
                    ORDER BY n.created_at DESC
                    LIMIT 3
                    """,
                    (user["id"],),
                )
                recent_notices = cursor.fetchall()

            c1, c2, c3 = st.columns(3)
            c1.metric("Total Students", total_students)
            c2.metric("My Assignments", my_assignments)
            c3.metric("Pending Reviews", pending_reviews)

            st.subheader("Recent Notices")
            if recent_notices:
                for n in recent_notices:
                    with st.container(border=True):
                        render_notice_card(n)
            else:
                st.info("No notices yet.")
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "Mark Attendance":
        st.subheader("📋 Mark Student Attendance")
        col1, col2, col3 = st.columns(3)
        with col1:
            attendance_date = st.date_input("Attendance Date", value=date.today())
        with col2:
            branch_filter = st.selectbox("Filter Branch", ["All"] + BRANCHES, key="mark_branch")
        with col3:
            sem_filter = st.selectbox("Filter Semester", ["All"] + SEMESTERS, key="mark_sem")

        try:
            query = """
                SELECT id, full_name, email, branch, semester
                FROM users
                WHERE role = 'Student'
            """
            params = []
            if branch_filter != "All":
                query += " AND branch = %s"
                params.append(branch_filter)
            if sem_filter != "All":
                query += " AND semester = %s"
                params.append(sem_filter)
            query += " ORDER BY full_name"

            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute(query, tuple(params))
                students = cursor.fetchall()

                # Load existing attendance for this date so teachers update instead of duplicating
                cursor.execute(
                    """
                    SELECT id, student_id, status
                    FROM attendance
                    WHERE attendance_date = %s
                    """,
                    (attendance_date,),
                )
                existing_map = {row["student_id"]: row for row in cursor.fetchall()}

            if not students:
                st.info("No students match the selected filters.")
                return

            if existing_map:
                st.caption(
                    f"Existing records found for {attendance_date.strftime('%d %b %Y')}. "
                    "Saving will update them without creating duplicates."
                )

            with st.form("mark_attendance_form"):
                selected_statuses = {}
                for student in students:
                    prev = existing_map.get(student["id"])
                    default_idx = 1 if (prev and prev["status"] == "Absent") else 0
                    label = (
                        f"{student['full_name']} ({student['email']}) — "
                        f"{student['branch'] or '-'} / {student['semester'] or '-'}"
                    )
                    selected_statuses[student["id"]] = st.radio(
                        label,
                        ["Present", "Absent"],
                        index=default_idx,
                        horizontal=True,
                        key=f"att_{attendance_date}_{student['id']}",
                    )
                save = st.form_submit_button("Save Attendance", type="primary")

            if save:
                with get_db_cursor(commit=True) as cursor:
                    for student in students:
                        sid = student["id"]
                        status = selected_statuses[sid]
                        if sid in existing_map:
                            cursor.execute(
                                """
                                UPDATE attendance
                                SET status = %s, teacher_id = %s
                                WHERE id = %s
                                """,
                                (status, user["id"], existing_map[sid]["id"]),
                            )
                        else:
                            cursor.execute(
                                """
                                INSERT INTO attendance (student_id, teacher_id, attendance_date, status)
                                VALUES (%s, %s, %s, %s)
                                """,
                                (sid, user["id"], attendance_date, status),
                            )
                st.success(f"Attendance saved for {len(students)} student(s) on {attendance_date}!")
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "Attendance Records":
        st.subheader("📈 Attendance Records")
        col1, col2 = st.columns(2)
        with col1:
            use_date = st.checkbox("Filter by specific date")
            filter_date = st.date_input("Select Date", value=date.today(), disabled=not use_date)
        with col2:
            student_search = st.text_input("Search student by name or email")

        try:
            query = """
                SELECT a.attendance_date, s.full_name AS student_name,
                       s.email AS student_email, s.branch, s.semester,
                       t.full_name AS marked_by, a.status
                FROM attendance a
                JOIN users s ON a.student_id = s.id
                JOIN users t ON a.teacher_id = t.id
                WHERE 1=1
            """
            params = []
            if use_date:
                query += " AND a.attendance_date = %s"
                params.append(filter_date)
            if student_search.strip():
                like = f"%{student_search.strip()}%"
                query += " AND (s.full_name LIKE %s OR s.email LIKE %s)"
                params.extend([like, like])
            query += " ORDER BY a.attendance_date DESC, s.full_name"

            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute(query, tuple(params))
                rows = cursor.fetchall()

            if rows:
                df = pd.DataFrame(rows).rename(
                    columns={
                        "attendance_date": "Date",
                        "student_name": "Student",
                        "student_email": "Email",
                        "branch": "Branch",
                        "semester": "Semester",
                        "marked_by": "Marked By",
                        "status": "Status",
                    }
                )
                st.dataframe(df, width="stretch", hide_index=True)
            else:
                st.info("No matching attendance records found.")
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "Assignments":
        st.subheader("📚 Assignment Management")
        tab_create, tab_manage = st.tabs(["Create Assignment", "My Assignments & Submissions"])

        with tab_create:
            with st.form("create_assignment_form", clear_on_submit=True):
                title = st.text_input("Assignment Title")
                col1, col2 = st.columns(2)
                with col1:
                    subject = st.text_input("Subject")
                    branch = st.selectbox("Target Branch", ["All"] + BRANCHES)
                with col2:
                    due_date = st.date_input("Due Date", value=date.today())
                    semester = st.selectbox("Target Semester", ["All"] + SEMESTERS)
                description = st.text_area("Instructions / Description", height=130)
                create_btn = st.form_submit_button("Create Assignment", type="primary")

            if create_btn:
                if not title.strip() or not subject.strip():
                    st.error("Please enter both Title and Subject.")
                else:
                    try:
                        with get_db_cursor(commit=True) as cursor:
                            cursor.execute(
                                """
                                INSERT INTO assignments
                                    (title, description, subject, branch, semester, due_date, teacher_id)
                                VALUES (%s, %s, %s, %s, %s, %s, %s)
                                """,
                                (
                                    title.strip(),
                                    description.strip(),
                                    subject.strip(),
                                    branch,
                                    semester,
                                    due_date,
                                    user["id"],
                                ),
                            )
                        st.success("Assignment created successfully!")
                    except mysql.connector.Error as error:
                        st.error(f"Database Error: {error}")

        with tab_manage:
            try:
                with get_db_cursor(dictionary=True) as cursor:
                    cursor.execute(
                        """
                        SELECT a.id, a.title, a.description, a.subject, a.branch,
                               a.semester, a.due_date, a.created_at,
                               COUNT(s.id) AS submission_count
                        FROM assignments a
                        LEFT JOIN assignment_submissions s ON s.assignment_id = a.id
                        WHERE a.teacher_id = %s
                        GROUP BY a.id
                        ORDER BY a.due_date DESC
                        """,
                        (user["id"],),
                    )
                    assignments = cursor.fetchall()

                if not assignments:
                    st.info("You have not created any assignments yet.")
                    return

                for a in assignments:
                    header = (
                        f"{a['title']} — {a['subject']} "
                        f"(Due: {a['due_date']} | Submissions: {a['submission_count']})"
                    )
                    with st.expander(header):
                        st.write(f"**Target:** {a['branch']} | {a['semester']}")
                        if a["description"]:
                            st.write(a["description"])

                        with get_db_cursor(dictionary=True) as cursor:
                            cursor.execute(
                                """
                                SELECT sub.id, sub.submission_text, sub.file_name, sub.file_path,
                                       sub.status, sub.grade, sub.feedback, sub.submitted_at,
                                       u.full_name AS student_name, u.email AS student_email
                                FROM assignment_submissions sub
                                JOIN users u ON sub.student_id = u.id
                                WHERE sub.assignment_id = %s
                                ORDER BY sub.submitted_at DESC
                                """,
                                (a["id"],),
                            )
                            submissions = cursor.fetchall()

                        if not submissions:
                            st.info("No student submissions yet.")
                            if st.button("🗑️ Delete Assignment", key=f"del_assign_{a['id']}"):
                                with get_db_cursor(commit=True) as cursor:
                                    cursor.execute(
                                        "DELETE FROM assignments WHERE id = %s AND teacher_id = %s",
                                        (a["id"], user["id"]),
                                    )
                                st.success("Assignment deleted.")
                                st.rerun()
                        else:
                            for sub in submissions:
                                with st.container(border=True):
                                    st.write(
                                        f"**{sub['student_name']}** ({sub['student_email']}) — "
                                        f"Status: `{sub['status']}`"
                                    )
                                    st.caption(f"Submitted: {sub['submitted_at']}")
                                    if sub["submission_text"]:
                                        st.write(sub["submission_text"])

                                    safe_path = get_safe_upload_path(sub["file_path"])
                                    if safe_path and sub["file_name"]:
                                        with open(safe_path, "rb") as f:
                                            st.download_button(
                                                f"⬇️ Download {sub['file_name']}",
                                                data=f.read(),
                                                file_name=sub["file_name"],
                                                key=f"dl_{sub['id']}",
                                            )

                                    with st.form(f"grade_form_{sub['id']}"):
                                        gcol1, gcol2 = st.columns([1, 2])
                                        with gcol1:
                                            grade = st.text_input(
                                                "Grade / Marks",
                                                value=sub["grade"] or "",
                                                placeholder="e.g. A / 9/10",
                                            )
                                        with gcol2:
                                            feedback = st.text_input(
                                                "Feedback",
                                                value=sub["feedback"] or "",
                                                placeholder="Short comment for student",
                                            )
                                        save_grade = st.form_submit_button("Save Review")

                                    if save_grade:
                                        with get_db_cursor(commit=True) as cursor:
                                            cursor.execute(
                                                """
                                                UPDATE assignment_submissions
                                                SET grade = %s, feedback = %s, status = 'Reviewed'
                                                WHERE id = %s
                                                """,
                                                (grade.strip() or None, feedback.strip() or None, sub["id"]),
                                            )
                                        st.success("Review saved!")
                                        st.rerun()
            except mysql.connector.Error as error:
                st.error(f"Database Error: {error}")

    elif page == "Notice Board":
        render_notice_board(user, can_post=True)


# ---------------------------------------------------------------------------
# Student Dashboard Pages
# ---------------------------------------------------------------------------
def render_student_dashboard(user: dict, page: str):
    if page == "Dashboard":
        show_banner("👨‍🎓 Student Dashboard", f"Welcome, {user['full_name']}")
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns(4)
            c1.write(f"**Email**\n{user['email']}")
            c2.write(f"**College**\n{user.get('college_name') or '-'}")
            c3.write(f"**Branch**\n{user.get('branch') or '-'}")
            c4.write(f"**Semester**\n{user.get('semester') or '-'}")

        try:
            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute(
                    """
                    SELECT
                        COUNT(*) AS total_classes,
                        SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) AS present_count
                    FROM attendance
                    WHERE student_id = %s
                    """,
                    (user["id"],),
                )
                att = cursor.fetchone()
                total_classes = int(att["total_classes"] or 0)
                present_count = int(att["present_count"] or 0)
                att_pct = round((present_count / total_classes) * 100, 1) if total_classes > 0 else 0.0

                cursor.execute(
                    """
                    SELECT COUNT(*) AS c
                    FROM assignments a
                    WHERE (a.branch = 'All' OR a.branch = %s)
                      AND (a.semester = 'All' OR a.semester = %s)
                      AND NOT EXISTS (
                          SELECT 1 FROM assignment_submissions s
                          WHERE s.assignment_id = a.id AND s.student_id = %s
                      )
                    """,
                    (user.get("branch"), user.get("semester"), user["id"]),
                )
                pending_count = cursor.fetchone()["c"]

                cursor.execute(
                    "SELECT COUNT(*) AS c FROM assignment_submissions WHERE student_id = %s",
                    (user["id"],),
                )
                submitted_count = cursor.fetchone()["c"]

                cursor.execute(
                    """
                    SELECT n.title, n.content, n.category, n.audience,
                           n.created_at, u.full_name AS author_name
                    FROM notices n
                    JOIN users u ON n.posted_by = u.id
                    WHERE n.audience IN ('All', 'Students')
                    ORDER BY n.created_at DESC
                    LIMIT 3
                    """
                )
                recent_notices = cursor.fetchall()

            m1, m2, m3 = st.columns(3)
            m1.metric("Attendance", f"{att_pct}%", f"{present_count}/{total_classes} Present")
            m2.metric("Pending Assignments", pending_count)
            m3.metric("Submitted Assignments", submitted_count)

            if total_classes > 0 and att_pct < 75:
                st.warning("Your attendance is below 75%. Try to attend upcoming classes regularly.")

            st.subheader("Latest Notices")
            if recent_notices:
                for n in recent_notices:
                    with st.container(border=True):
                        render_notice_card(n)
            else:
                st.info("No notices posted yet.")
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "My Attendance":
        st.subheader("📅 My Attendance")
        try:
            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute(
                    """
                    SELECT a.attendance_date, a.status, t.full_name AS teacher_name
                    FROM attendance a
                    JOIN users t ON a.teacher_id = t.id
                    WHERE a.student_id = %s
                    ORDER BY a.attendance_date DESC
                    """,
                    (user["id"],),
                )
                records = cursor.fetchall()

            if not records:
                st.info("No attendance records available yet.")
                return

            total = len(records)
            present = sum(1 for r in records if r["status"] == "Present")
            absent = total - present
            pct = round((present / total) * 100, 1)

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total Classes", total)
            c2.metric("Present", present)
            c3.metric("Absent", absent)
            c4.metric("Attendance %", f"{pct}%")

            if pct < 75:
                st.warning("Attention: Your attendance is currently below 75%.")

            chart_df = pd.DataFrame({"Count": [present, absent]}, index=["Present", "Absent"])
            st.bar_chart(chart_df)

            df = pd.DataFrame(records).rename(
                columns={
                    "attendance_date": "Date",
                    "status": "Status",
                    "teacher_name": "Marked By",
                }
            )
            st.dataframe(df, width="stretch", hide_index=True)
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "Assignments":
        st.subheader("📚 My Assignments")
        status_filter = st.radio(
            "Filter",
            ["All", "Pending", "Submitted"],
            horizontal=True,
        )

        try:
            with get_db_cursor(dictionary=True) as cursor:
                cursor.execute(
                    """
                    SELECT a.id, a.title, a.description, a.subject, a.branch,
                           a.semester, a.due_date, u.full_name AS teacher_name,
                           sub.id AS submission_id, sub.submission_text,
                           sub.file_name, sub.status AS sub_status,
                           sub.grade, sub.feedback, sub.submitted_at
                    FROM assignments a
                    JOIN users u ON a.teacher_id = u.id
                    LEFT JOIN assignment_submissions sub
                        ON sub.assignment_id = a.id AND sub.student_id = %s
                    WHERE (a.branch = 'All' OR a.branch = %s)
                      AND (a.semester = 'All' OR a.semester = %s)
                    ORDER BY a.due_date ASC
                    """,
                    (user["id"], user.get("branch"), user.get("semester")),
                )
                assignments = cursor.fetchall()

            if status_filter == "Pending":
                assignments = [a for a in assignments if not a["submission_id"]]
            elif status_filter == "Submitted":
                assignments = [a for a in assignments if a["submission_id"]]

            if not assignments:
                st.info("No assignments found for your filter.")
                return

            for a in assignments:
                badge = a["sub_status"] if a["submission_id"] else "Pending"
                with st.expander(f"{a['title']} — {a['subject']} (Due: {a['due_date']} | {badge})"):
                    st.write(f"**Teacher:** {a['teacher_name']}")
                    if a["description"]:
                        st.write(a["description"])

                    if a["submission_id"]:
                        st.success(f"Status: {a['sub_status']} (Submitted: {a['submitted_at']})")
                        if a["grade"]:
                            st.write(f"**Grade:** {a['grade']}")
                        if a["feedback"]:
                            st.write(f"**Teacher Feedback:** {a['feedback']}")
                        if a["file_name"]:
                            st.caption(f"Attached file: {a['file_name']}")

                    with st.form(f"submit_assign_{a['id']}"):
                        answer = st.text_area(
                            "Your Answer / Notes / Link",
                            value=a["submission_text"] or "",
                            height=110,
                        )
                        uploaded = st.file_uploader(
                            f"Optional file attachment (max {MAX_UPLOAD_MB} MB)",
                            type=sorted(ALLOWED_UPLOAD_EXTENSIONS),
                            key=f"file_{a['id']}",
                        )
                        btn_label = "Update Submission" if a["submission_id"] else "Submit Assignment"
                        submitted = st.form_submit_button(btn_label, type="primary")

                    if submitted:
                        if not answer.strip() and uploaded is None and not a["file_name"]:
                            st.error("Please enter an answer or attach a file before submitting.")
                        else:
                            try:
                                orig_name = a["file_name"]
                                stored_name = None
                                if uploaded is not None:
                                    orig_name, stored_name = save_uploaded_file(uploaded)

                                with get_db_cursor(commit=True) as cursor:
                                    if a["submission_id"]:
                                        if stored_name:
                                            cursor.execute(
                                                """
                                                UPDATE assignment_submissions
                                                SET submission_text = %s,
                                                    file_name = %s,
                                                    file_path = %s,
                                                    status = 'Submitted'
                                                WHERE id = %s
                                                """,
                                                (answer.strip(), orig_name, stored_name, a["submission_id"]),
                                            )
                                        else:
                                            cursor.execute(
                                                """
                                                UPDATE assignment_submissions
                                                SET submission_text = %s,
                                                    status = 'Submitted'
                                                WHERE id = %s
                                                """,
                                                (answer.strip(), a["submission_id"]),
                                            )
                                    else:
                                        cursor.execute(
                                            """
                                            INSERT INTO assignment_submissions
                                                (assignment_id, student_id, submission_text, file_name, file_path)
                                            VALUES (%s, %s, %s, %s, %s)
                                            """,
                                            (a["id"], user["id"], answer.strip(), orig_name, stored_name),
                                        )
                                st.success("Assignment submitted successfully!")
                                st.rerun()
                            except ValueError as err:
                                st.error(str(err))
                            except mysql.connector.Error as error:
                                st.error(f"Database Error: {error}")
        except mysql.connector.Error as error:
            st.error(f"Database Error: {error}")

    elif page == "Notice Board":
        render_notice_board(user, can_post=False)


# ---------------------------------------------------------------------------
# Main App Entry Point
# ---------------------------------------------------------------------------
def main():
    init_session_state()

    if not ensure_tables_exist():
        return

    if not st.session_state.logged_in:
        st.sidebar.title("🎓 CampusMate")
        menu = st.sidebar.radio("Navigation", ["Login", "Student Registration"])
        if menu == "Student Registration":
            render_registration_page()
        else:
            render_login_page()
        return

    user = st.session_state.user
    role = user["role"]

    with st.sidebar:
        st.title("🎓 CampusMate")
        st.write(f"**{user['full_name']}**")
        st.caption(f"Role: {role}")
        st.divider()

        if role == "Admin":
            nav_items = [
                "Overview",
                "Students",
                "Teachers",
                "Attendance Overview",
                "Assignments",
                "Notice Board",
            ]
        elif role == "Teacher":
            nav_items = [
                "Dashboard",
                "Mark Attendance",
                "Attendance Records",
                "Assignments",
                "Notice Board",
            ]
        else:
            nav_items = [
                "Dashboard",
                "My Attendance",
                "Assignments",
                "Notice Board",
            ]

        page = st.radio("Menu", nav_items)
        st.divider()
        if st.button("Logout", width="stretch"):
            st.session_state.logged_in = False
            st.session_state.user = None
            st.rerun()

    if role == "Admin":
        render_admin_dashboard(user, page)
    elif role == "Teacher":
        render_teacher_dashboard(user, page)
    elif role == "Student":
        render_student_dashboard(user, page)
    else:
        st.error("Unknown user role.")


if __name__ == "__main__":
    main()
