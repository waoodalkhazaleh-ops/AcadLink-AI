# AcadLink-AI — User Interface

## Overview

The user interface provides academic support services
for students and the Head of Department at
Al al-Bayt University.

## Technologies

- Python
- Streamlit
- SQLite

## Student Features

- User authentication.
- Academic chat interface.
- Submit academic requests.
- Track request status.
- View department replies.

## Head of Department Features

- View student requests.
- Filter requests by status.
- Update request status.
- Respond to student requests.
- View system statistics.

## Database Integration

The interface connects to the SQLite database
through the db_manager.py module.

## Installation

Run the following command from the project root:

```bash
pip install -r user_interface/requirements.txt
```

## Initialize the Database

```bash
python database/init_db.py
```

## Run the Application

```bash
python -m streamlit run user_interface/app.py
```

## Current Status

- Database integration: Completed.
- Authentication prototype: Completed.
- Request management: Tested.
- User interface design: Implemented.
- Official university authentication: Pending.
- AI engine integration: Pending.
- Knowledge management: Pending.

## Security

Passwords are stored as salted hashes.
Student and administrator permissions are separated.
The local database and demo credentials must not
be uploaded to GitHub.
