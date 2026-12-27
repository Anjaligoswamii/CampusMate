# CampusMate

College Management System built with **Python**, **Streamlit**, and **MySQL**.

## Features

- **Admin**: Manage teachers, view students and teachers, monitor attendance and assignments, and post/manage notices.
- **Teacher**: Mark and update attendance, view attendance records, create and grade assignments, and post notices.
- **Student**: Register/login, view attendance summaries, view and submit assignments with file uploads, and read notices.

## Tech Stack

- **Frontend / App Framework**: Streamlit
- **Database**: MySQL (`mysql-connector-python`)
- **Security**: Password hashing with `bcrypt`
- **Data Processing**: `pandas`

## Project Structure

```text
├── app.py                      # Main Streamlit application
├── db.py                       # Database connection, schema setup & helpers
├── config.example.py           # Template for local MySQL credentials
├── create_admin.py             # CLI script to securely reset an Admin password
├── schema_additions.sql        # Optional SQL schema for assignments & notices
├── requirements.txt            # Python dependencies
└── .streamlit/
    └── secrets.toml.example    # Template for Streamlit Cloud secrets
```

## Local Setup

1. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

2. Create your local database config:

   ```bash
   cp config.example.py config.py
   ```

   Update `config.py` with your local MySQL credentials. (`config.py` is ignored by Git.)

3. Run the app:

   ```bash
   streamlit run app.py
   ```

## Deploying on Streamlit Community Cloud

> Note: GitHub Pages only hosts static HTML/CSS/JS sites and cannot run Python/Streamlit apps. Use **Streamlit Community Cloud** with a hosted MySQL database (e.g., Aiven, TiDB Cloud, or Railway).

1. Make sure your hosted MySQL database has the `users` and `attendance` tables ready (the app automatically creates `assignments`, `assignment_submissions`, and `notices` on startup, or you can run `schema_additions.sql`).
2. Go to [Streamlit Community Cloud](https://share.streamlit.io/) and click **New app**.
3. Select this repository (`Anjaligoswamii/CampusMate`), branch `main`, and main file path `app.py`.
4. Open **Advanced settings → Secrets** and add your MySQL credentials in TOML format (see `.streamlit/secrets.toml.example`):

   ```toml
   [mysql]
   host = "your-mysql-host"
   port = 3306
   user = "your-mysql-user"
   password = "your-mysql-password"
   database = "campusmate_db"
   ```

5. Click **Deploy!**

## Security Notes

- Never commit `config.py`, `.env`, `.streamlit/secrets.toml`, or any file containing hardcoded passwords.
- Use `create_admin.py` (which uses hidden `getpass` input) to reset an Admin password securely.
