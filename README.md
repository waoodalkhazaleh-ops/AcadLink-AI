# AcadLink-AI Backend

## Technologies

- Python
- FastAPI
- Uvicorn
- SQLite

## Features

- Authentication and role-based authorization.
- Conversation management.
- Student requests and administrative replies.
- Document management and version history.
- Academic announcements.
- Dashboard statistics.
- Re-indexing queue management.

## Installation

Run from the project root:

    pip install -r backend/requirements.txt

## Database Initialization

    python database/init_db.py

## Run Backend

    python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

## API Documentation

http://127.0.0.1:8000/docs

## Current Limitations

- AI engine integration is pending.
- Streamlit-to-API integration is pending.
- Actual re-indexing is pending.
- Complete API testing is pending.
- Authentication is intended for local development.
