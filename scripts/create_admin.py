"""Safely create or promote an administrator account from the command line.

Usage:
    python -m scripts.create_admin --name "Admin User" --email "admin@example.com" --password "StrongPassword123"
    # Or interactively omit --password to be prompted securely with getpass.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import select

from app.database import SessionLocal
from app.models import User
from app.schemas.forms import normalize_email, validate_password
from app.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or promote a Cart Pulse admin user.")
    parser.add_argument("--name", required=True, help="Full name of the administrator")
    parser.add_argument("--email", required=True, help="Unique email address")
    parser.add_argument("--password", required=False, help="Password (omit to enter interactively)")
    args = parser.parse_args()

    email = normalize_email(args.email)
    password = args.password or getpass.getpass("Admin password (8+ chars, letters & numbers): ")
    validate_password(password)

    db = SessionLocal()
    try:
        existing = db.scalar(select(User).where(User.email == email))
        if existing:
            existing.full_name = args.name.strip()
            existing.password_hash = hash_password(password)
            existing.role = "admin"
            existing.is_active = True
            db.commit()
            print(f"Updated existing account '{email}' with admin privileges.")
        else:
            db.add(
                User(
                    full_name=args.name.strip(),
                    email=email,
                    password_hash=hash_password(password),
                    role="admin",
                    is_active=True,
                )
            )
            db.commit()
            print(f"Created new admin account '{email}'.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
