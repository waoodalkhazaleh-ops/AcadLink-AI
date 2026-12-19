"""Test account approval against a disposable database copy."""
import tempfile
import sqlite3
from pathlib import Path
from contextlib import closing
import db_manager as db
import account_requests as accounts

def test_accounts():
    original = db.DB_PATH
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "test.db"
        with closing(sqlite3.connect(original)) as source, closing(sqlite3.connect(path)) as target:
            source.backup(target)
        db.DB_PATH = path
        try:
            import secrets
            prefix = "VERIFY" + secrets.token_hex(5)
            admin = db.create_user(prefix + "A", "Test Admin", "TestPass!23", "admin")
            student = db.create_user(prefix + "S", "Test Student", "TestPass!23")
            accounts.submit(prefix + "N", "New Student", "TestPass!23")
            assert db.login(prefix + "N", "TestPass!23") is None
            row = next(r for r in accounts.pending(admin) if r["university_id"] == prefix + "N")
            assert "password_hash" not in row
            for fn in (lambda: accounts.pending(student), lambda: accounts.decide(student, row["request_id"], True)):
                try:
                    fn()
                except PermissionError:
                    pass
                else:
                    raise AssertionError("Unauthorized access")
            accounts.decide(admin, row["request_id"], True)
            assert db.login(prefix + "N", "TestPass!23")["role"] == "student"
            accounts.submit(prefix + "D", "Decline", "TestPass!23")
            row = next(r for r in accounts.pending(admin) if r["university_id"] == prefix + "D")
            accounts.decide(admin, row["request_id"], False)
            assert db.login(prefix + "D", "TestPass!23") is None
            try:
                accounts.submit(prefix + "S", "Duplicate", "TestPass!23")
            except ValueError:
                pass
            else:
                raise AssertionError("Duplicate account accepted")
            print("PASS: pending login blocked; hashes hidden; approval permissions; approved login; rejection; duplicate blocked.")
        finally:
            db.DB_PATH = original

if __name__ == "__main__":
    test_accounts()
