"""CLI helper to securely update an Admin account's password in CampusMate.

Uses credentials from config.py via db.py and hides password input using getpass.
Does not delete any records or expose existing passwords.
"""

from getpass import getpass
import mysql.connector 

from db import get_db_cursor, hash_password, is_valid_email


def main():
    print("=== CampusMate Admin Password Reset ===")
    email = input("Enter Admin Email: ").strip().lower()

    if not is_valid_email(email):
        print("Error: Please enter a valid email address.")
        return

    new_password = getpass("Enter New Admin Password (hidden): ")
    confirm_password = getpass("Confirm New Admin Password (hidden): ")

    if len(new_password) < 8:
        print("Error: Password must be at least 8 characters long.")
        return

    if new_password != confirm_password:
        print("Error: Passwords do not match.")
        return

    try:
        hashed = hash_password(new_password)
        with get_db_cursor(commit=True) as cursor:
            cursor.execute(
                """
                UPDATE users
                SET password_hash = %s
                WHERE email = %s AND role = 'Admin'
                """,
                (hashed, email),
            )
            if cursor.rowcount > 0:
                print("Admin password updated successfully!")
            else:
                print("No Admin account found with that email.")
    except mysql.connector.Error as error:
        print(f"Database Error: {error}")


if __name__ == "__main__":
    main()