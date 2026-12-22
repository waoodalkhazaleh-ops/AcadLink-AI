import tempfile
import sqlite3
from pathlib import Path
from contextlib import closing
import db_manager as db


def test_database():
    original_path = db.DB_PATH

    with tempfile.TemporaryDirectory() as folder:

        test_path = Path(folder) / "test.db"

        with closing(sqlite3.connect(original_path)) as source:
            with closing(sqlite3.connect(test_path)) as target:
                source.backup(target)

        db.DB_PATH = test_path

        try:
            student = db.create_user(
                "TEST001",
                "Test Student",
                "Student123!"
            )
            print("PASS: Student creation")

            admin = db.create_user(
                "ADMIN001",
                "Test Admin",
                "Admin123!",
                role="admin"
            )
            print("PASS: Admin creation")

            second_student = db.create_user(
                "TEST002",
                "Second Student",
                "Student456!"
            )

            assert db.login(
                "TEST001", "Student123!"
            )["user_id"] == student

            print("PASS: Correct login")

            assert db.login(
                "TEST001", "wrongpassword"
            ) is None

            print("PASS: Wrong password rejected")

            conversation = db.create_conversation(
                student
            )

            db.save_message(
                student,
                conversation,
                "student",
                "What are the graduation requirements?"
            )

            assert len(db.get_messages(
                student, conversation
            )) == 1

            print("PASS: Conversation and messages")

            request = db.create_request(
                student,
                "I need academic assistance."
            )

            print("PASS: Request creation")

            db.update_request_status(
                admin, request, "in_review"
            )

            assert db.get_student_requests(
                student
            )[0]["status"] == "in_review"

            print("PASS: Request status update")

            db.reply_to_request(
                admin,
                request,
                "Please visit the department."
            )

            assert db.get_student_requests(
                student
            )[0]["status"] == "answered"

            assert len(db.get_request_replies(
                student, request
            )) == 1

            print("PASS: Admin reply")

            assert db.get_request_replies(
                second_student, request
            ) == []

            assert db.get_messages(
                second_student, conversation
            ) == []

            print("PASS: Student data isolation")

            try:
                db.get_all_requests(student)
            except PermissionError:
                print("PASS: Admin access protection")
            else:
                raise AssertionError(
                    "Unauthorized access allowed"
                )

            db.save_knowledge_gap(
                "Unknown academic question"
            )

            print("PASS: Knowledge gap recording")

            stats = db.get_statistics(admin)

            with open(Path(__file__).resolve().parent.parent / "data_collection" / "corpus" / "documents.jsonl", encoding="utf-8") as file:
                expected_documents = sum(1 for line in file if line.strip())
            assert stats["documents"] == expected_documents
            with open(Path(__file__).resolve().parent.parent / "data_collection" / "preprocessed" / "chunks.jsonl", encoding="utf-8") as file:
                expected_chunks = sum(1 for line in file if line.strip())
            assert stats["chunks"] == expected_chunks

            print("PASS: Knowledge base statistics")

        finally:
            db.DB_PATH = original_path

    print("سس\nALL TESTS PASSED!")


if __name__ == "__main__":
    test_database()