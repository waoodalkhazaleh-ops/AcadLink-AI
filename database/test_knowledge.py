import sqlite3
import tempfile
from pathlib import Path
from contextlib import closing

import db_manager as db


def run_tests():

    original_path = db.DB_PATH

    with tempfile.TemporaryDirectory() as folder:

        test_path = Path(folder) / "test.db"

        with closing(sqlite3.connect(original_path)) as source:
            with closing(sqlite3.connect(test_path)) as target:
                source.backup(target)

        db.DB_PATH = test_path

        try:

            student_id = db.create_user(
                "KNOWLEDGE_TEST_STUDENT",
                "Test Student",
                "TestStudent2026!",
                "student"
            )

            admin_id = db.create_user(
                "KNOWLEDGE_TEST_ADMIN",
                "Test Admin",
                "TestAdmin2026!",
                "admin"
            )

            # Test 1: Add document

            doc_uid = db.add_document(
                admin_id,
                "Test Document",
                "Academic",
                "",
                "Original document content"
            )

            assert doc_uid

            print("PASS 1: Add document")

            # Test 2: Retrieve documents

            documents = db.get_documents(admin_id)

            assert any(
                doc["doc_uid"] == doc_uid
                for doc in documents
            )

            print("PASS 2: Retrieve documents")

            # Test 3: Update document

            version = db.update_document(
                admin_id,
                doc_uid,
                "Updated Document",
                "Academic",
                "",
                "Updated document content"
            )

            assert version == 2

            print("PASS 3: Update document")

            # Test 4: Version history

            versions = db.get_document_versions(
                admin_id,
                doc_uid
            )

            assert len(versions) == 2
            assert versions[0]["content"] == "Updated document content"
            assert versions[1]["content"] == "Original document content"

            print("PASS 4: Document version history")

            # Test 5: Re-indexing queue

            jobs = db.get_reindex_jobs(admin_id)

            document_jobs = [
                job for job in jobs
                if job["doc_uid"] == doc_uid
            ]

            assert len(document_jobs) == 2

            assert all(
                job["status"] == "pending"
                for job in document_jobs
            )

            print("PASS 5: Re-indexing queue")

            # Test 6: Add announcement

            announcement_id = db.add_announcement(
                admin_id,
                "Training Announcement",
                "Test announcement content"
            )

            assert announcement_id > 0

            print("PASS 6: Add announcement")

            # Test 7: Student views announcement

            announcements = db.get_announcements(
                student_id
            )

            assert any(
                item["announcement_id"] == announcement_id
                for item in announcements
            )

            print("PASS 7: Student views announcement")

            # Test 8: Update announcement

            db.update_announcement(
                admin_id,
                announcement_id,
                "Updated Announcement",
                "Updated content",
                True
            )

            announcements = db.get_announcements(
                student_id
            )

            assert any(
                item["announcement_id"] == announcement_id
                and item["title"] == "Updated Announcement"
                and item["content"] == "Updated content"
                for item in announcements
            )

            print("PASS 8: Update announcement")

            # Test 9: Hide announcement

            db.update_announcement(
                admin_id,
                announcement_id,
                "Updated Announcement",
                "Updated content",
                False
            )

            announcements = db.get_announcements(
                student_id
            )

            assert not any(
                item["announcement_id"] == announcement_id
                for item in announcements
            )

            print("PASS 9: Hide announcement")

            # Test 10: Student cannot add documents

            try:

                db.add_document(
                    student_id,
                    "Unauthorized Document",
                    "Academic",
                    "",
                    "Unauthorized content"
                )

            except PermissionError:
                print("PASS 10: Document access protection")

            else:
                raise AssertionError(
                    "Student gained unauthorized access"
                )

            # Test 11: Student cannot add announcements

            try:

                db.add_announcement(
                    student_id,
                    "Unauthorized Announcement",
                    "Unauthorized content"
                )

            except PermissionError:
                print("PASS 11: Announcement access protection")

            else:
                raise AssertionError(
                    "Student gained unauthorized access"
                )

            # Test 12: Database integrity

            with db.get_connection() as conn:

                result = conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0]

                assert result == "ok"

                errors = conn.execute(
                    "PRAGMA foreign_key_check"
                ).fetchall()

                assert len(errors) == 0

            print("PASS 12: Database integrity")

            print("\nAll 12 knowledge management tests passed!")

        finally:

            db.DB_PATH = original_path


if __name__ == "__main__":
    run_tests()
