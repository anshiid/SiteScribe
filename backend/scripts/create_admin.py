import getpass
import sys

from sqlalchemy import func, select

from app.core.security import hash_password
from app.db.models import Role, User, Workspace
from app.db.session import SessionLocal

MIN_PASSWORD_LENGTH = 12


def main() -> None:
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(User)) > 0:
            print("Users already exist. This script only creates the very first admin.")
            sys.exit(1)

        workspace_name = input("Workspace name: ").strip()
        full_name = input("Admin full name: ").strip()
        email = input("Admin email: ").strip().lower()
        if not (workspace_name and full_name and "@" in email):
            print("Workspace name, full name and a valid email are required.")
            sys.exit(1)

        password = getpass.getpass(f"Password (min {MIN_PASSWORD_LENGTH} chars): ")
        if len(password) < MIN_PASSWORD_LENGTH:
            print("Password is too short.")
            sys.exit(1)
        if password != getpass.getpass("Repeat password: "):
            print("Passwords do not match.")
            sys.exit(1)

        workspace = Workspace(name=workspace_name)
        db.add(workspace)
        db.flush()
        db.add(
            User(
                workspace_id=workspace.id,
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                role=Role.ADMIN.value,
            )
        )
        db.commit()
        print(f"Admin {email} created.")


if __name__ == "__main__":
    main()
