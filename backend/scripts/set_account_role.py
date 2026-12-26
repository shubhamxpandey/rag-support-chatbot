"""Manage account roles from a trusted terminal."""

import argparse
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv
from email_validator import EmailNotValidError, validate_email
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.accounts.store import AccountStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("role", choices=("super_admin", "admin", "user"))
    parser.add_argument("--new-account-password-file", type=Path, help="Create a new account and save its generated password to a private file.")
    target = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    try:
        email = validate_email(target.email, check_deliverability=False).normalized.casefold()
    except EmailNotValidError as error:
        parser.error(str(error))
    if not os.getenv("DATABASE_URL"):
        parser.error("Set DATABASE_URL first.")
    with ConnectionPool(os.environ["DATABASE_URL"], min_size=1, max_size=1, open=False,
                        timeout=5, kwargs={"row_factory": dict_row}) as database:
        store = AccountStore(database)
        if target.new_account_password_file:
            path = target.new_account_password_file
            password = secrets.token_urlsafe(32)
            try:
                descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                parser.error("The password file already exists. Choose a new path.")
            try:
                with os.fdopen(descriptor, "w") as output:
                    output.write(password + "\n")
                account = store.create(email, password, role=target.role)
                if not account:
                    parser.error("That account already exists. Set its role without the creation option.")
            except BaseException:
                path.unlink(missing_ok=True)
                raise
        else:
            account = store.set_role(email, target.role)
    if not account:
        parser.error("No account matches that email. Create it via the dashboard first.")
    print(f"{account['email']} is now a {account['role']}.")
    if target.new_account_password_file:
        print(f"Generated password saved locally in {target.new_account_password_file}.")


if __name__ == "__main__":
    main()
