# AcadLink-AI UI — Academic edition

## Getting started
Copy both provided folders into the existing project root; merge folders and replace the UI app and README when prompted. Preserve the existing database and backend. Run from the project root:
```powershell
python -m streamlit run user_interface/app.py
```
Run database/init_db.py first if the database has not yet been initialized. Existing demo accounts work unchanged. Do not upload acadlink.db or actual student credentials to GitHub.

## What's new
- Ivory, emerald and gold interface; original university photos supplied by the team; animated mascot and team attribution.
- Arabic usage guide; optional browser speech synthesis requires an installed Arabic voice.
- Student account requests: local account and separate password, pending administrative verification. A new SQLite table account_requests is created when account features are first used. Existing users and their data remain intact.
- Only authenticated admin users may view or approve requests. Password hashes are not returned in the review listing. Approval creates a student account; rejection removes the pending request. The department must independently validate the student identity against authorized records.
- Pagination for document browsing.

## Scope
Microsoft SSO is not implemented. Keep the local password separate from university credentials. This is a classroom prototype (not production authentication); it does not verify enrollment automatically. AI generation, automatic reindexing, and fully API-mediated UI integration remain pending. Existing chat and request flows are retained.

## Test
```powershell
python database/test_account_requests.py
```
The test uses a disposable copy of the existing database.

## Team
وعود الخزاعلة · شهد غفار · هالة البردان · مريم غزاوي
