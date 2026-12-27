"""Template MySQL configuration for CampusMate.

Copy this file to `config.py` and replace the placeholder values
with your own MySQL credentials.
"""

import os

DB_CONFIG = {
    "host": os.environ.get("CAMPUSMATE_DB_HOST", "localhost"),
    "port": int(os.environ.get("CAMPUSMATE_DB_PORT", "3306")),
    "user": os.environ.get("CAMPUSMATE_DB_USER", "your_mysql_user"),
    "password": os.environ.get("CAMPUSMATE_DB_PASSWORD", "your_mysql_password"),
    "database": os.environ.get("CAMPUSMATE_DB_NAME", "campusmate_db"),
}