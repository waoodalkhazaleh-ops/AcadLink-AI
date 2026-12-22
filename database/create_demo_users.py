import db_manager as db
from getpass import getpass

print("AcadLink-AI - Account Creation")

university_id = input("Account ID: ").strip()
full_name = input("Full name: ").strip()

role = input("Role (student/admin): ").strip().lower()

if role not in ("student", "admin"):
    print("Invalid role.")
    raise SystemExit(1)

password = getpass("Password: ")
confirm = getpass("Confirm password: ")

if len(password) < 8:
    print("Password must contain at least 8 characters.")

elif password != confirm:
    print("Passwords do not match.")

else:
    try:
        db.create_user(
            university_id,
            full_name,
            password,
            role
        )

        print("Account created successfully.")

    except Exception as error:
        print(f"Error: {error}")