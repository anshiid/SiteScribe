import getpass
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import User
from app.db.session import SessionLocal

MIN_PASSWORD_LENGTH = 12


def main() -> None:
    email = input("User email: ").strip().lower()
    password = getpass.getpass(f"New password (min {MIN_PASSWORD_LENGTH} chars): ")
    if len(password) < MIN_PASSWORD_LENGTH:
        print("Password is too short.")
        sys.exit(1)
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.")
        sys.exit(1)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            print("No such user.")
            sys.exit(1)
        user.password_hash = hash_password(password)
        db.commit()
        print(f"Password updated for {email}.")


if __name__ == "__main__":
    main()
