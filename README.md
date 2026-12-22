# AcadLink-AI

An Intelligent Academic Assistant for the Data Science and Artificial Intelligence Department.

## Overview

**AcadLink-AI** is an AI-powered academic assistant designed to facilitate communication between students of the Data Science and Artificial Intelligence Department and the department chair, who also teaches several courses.

The system aims to reduce repetitive academic inquiries, improve access to reliable academic information, and organize student requests through an interactive conversational interface.

Students can ask questions in natural language about course registration, course sections, study plans, academic requirements, graduation projects, deadlines, and other department-related matters.

The assistant is designed to provide answers based on approved academic documents and knowledge sources. When an inquiry requires a decision or human intervention, the system organizes and forwards the request to the department chair for review and response.

## Project Objectives

- Provide students with easy access to reliable academic information.
- Reduce the workload associated with repetitive student inquiries.
- Understand and classify student questions using Natural Language Processing (NLP).
- Retrieve relevant information and generate grounded answers using Retrieval-Augmented Generation (RAG).
- Manage inquiries that require human intervention through an agentic workflow.
- Maintain an up-to-date academic knowledge base.
- Identify knowledge gaps and frequently asked questions.
- Evaluate the system's accuracy, reliability, and effectiveness.

## Key Features

### 1. Intelligent Question Understanding

- Process students' questions expressed in natural language.
- Classify inquiries according to their intent and category.
- Identify questions that require direct answers or human intervention.

### 2. Retrieval-Augmented Generation (RAG)

- Retrieve relevant information from approved academic documents.
- Generate answers grounded in the available knowledge base.
- Provide source references and information update dates when available.
- Handle missing, outdated, or conflicting information cautiously.
- Avoid generating unsupported academic information.

### 3. Agentic Inquiry Management

- Determine the appropriate workflow for each inquiry.
- Forward inquiries requiring academic decisions to the department chair.
- Track inquiry status through stages such as New, Under Review, and Answered.
- Associate responses with the correct student and inquiry.
- Allow students to follow up on their requests through the same interface.

### 4. Academic Knowledge Management

- Allow the department chair to add and update approved academic information.
- Manage changes to academic documents and their versions.
- Support future updates to the searchable knowledge base when information changes.
- Identify unanswered and frequently repeated questions.

### 5. Dashboard and Analytics

- Provide a dedicated dashboard for the department chair.
- Display unresolved inquiries.
- Identify gaps in the academic knowledge base.
- Monitor inquiry statistics.
- Support future analytics for frequently asked questions and average response time.

### 6. Student and Administrator Interfaces

- Academic conversational interface.
- Student account registration requests.
- Administrative approval of student accounts.
- Student request submission and tracking.
- Department chair dashboard.
- Academic announcements.
- Interactive usage guide.
- Animated academic assistant.
- Optional voice guidance.
- Responsive academic interface featuring university photographs.

## Technologies

- **Programming Language:** Python
- **Natural Language Processing:** NLP techniques
- **Information Retrieval:** BM25
- **Answer Generation:** Retrieval-Augmented Generation (planned integration)
- **Workflow Management:** Agentic AI (planned integration)
- **Database Management:** SQLite
- **Backend:** FastAPI
- **Backend Server:** Uvicorn
- **User Interface:** Streamlit
- **Testing:** Python database and retrieval tests
- **Version Control:** Git and GitHub

## System Workflow

The intended integrated system workflow is:

1. The student submits an academic question through the conversational interface.
2. The system processes the question and identifies its intent.
3. The system determines whether the question can be answered using the available academic knowledge base.
4. If sufficient information is available, the RAG pipeline retrieves relevant sources and generates a grounded response.
5. If the question requires a decision, clarification, or unavailable information, the system creates an inquiry for the department chair.
6. The department chair reviews the inquiry and submits a response through the administrative dashboard.
7. The system updates the inquiry status and delivers the response to the appropriate student.
8. Unanswered questions and recurring knowledge gaps can be collected for future review.

## Database Management

The project uses SQLite to manage academic information and application data.

The database includes:

- users
- documents
- chunks
- conversations
- messages
- requests
- request_replies
- knowledge_gaps
- announcements
- document_versions
- reindex_queue
- account_requests

The account_requests table is initialized when the account registration feature is first used.

Primary and foreign keys are used to identify records and maintain relationships between tables.

The database initialization imports processed knowledge units and text chunks from the updated academic corpus.

## Security and Privacy

The local authentication prototype includes:

- Password hashing.
- Random password salts.
- PBKDF2-HMAC-SHA256.
- Authentication and role-based authorization.
- Student data isolation.
- Administrative account approval.
- Parameterized SQL queries.
- Temporary authentication tokens in the backend.
- Database integrity and foreign key checks.

Students create separate passwords for AcadLink-AI. The application does not request or store Microsoft account passwords.

Administrative verification is required before approving new student accounts.

Official university authentication integration remains a future improvement.

## Backend

The FastAPI backend provides application programming interfaces for:

- Authentication and role-based authorization.
- Conversation management.
- Student requests and administrative replies.
- Document management and version history.
- Academic announcements.
- Dashboard statistics.
- Re-indexing queue management.

## Evaluation Plan

The system will be evaluated using appropriate metrics, including:

- **Question Classification:** Accuracy, precision, recall, and F1-score.
- **Information Retrieval:** Precision@K, Recall@K, and ranking quality.
- **Answer Quality:** Relevance, factual consistency, and support from retrieved sources.
- **Inquiry Management:** Correct routing, status tracking, and response delivery.
- **System Effectiveness:** Response time, unresolved inquiries, and knowledge coverage.

The evaluation methods and datasets will be finalized during development.

## Database Testing

Database tests cover:

- User account creation.
- Successful and unsuccessful login.
- Conversation and message management.
- Request creation and status updates.
- Administrative replies.
- Student data isolation.
- Administrator access protection.
- Knowledge management and statistics.
- Document versioning.
- Academic announcement management.
- Student registration approval.
- Duplicate account prevention.

## Project Scope

The initial scope focuses on academic inquiries related to the Data Science and Artificial Intelligence Department. The system is intended to support academic communication rather than replace the department chair or make independent academic decisions.

All decisions requiring official approval remain under human supervision.

## Project Status

| Stage | Status |
|---|---|
| Data collection (team, manual) | Completed |
| Automated scraping of the university website | Completed (scheduled every semester) |
| Unified knowledge corpus | Completed |
| Preprocessing for BM25 | Completed |
| BM25 retrieval and evaluation | Completed |
| SQLite database | Implemented |
| Backend API | Implemented — connected to the agent and BM25 retrieval |
| Student interface | Implemented |
| Department chair dashboard | Implemented |
| Local authentication | Implemented |
| Student account approval | Implemented |
| Agent workflow (routing, escalation, request tracking) | Integrated (`integration/engine.py`) |
| LLM answer generation with citations | Pending — answers are currently extractive (copied from the sources, never invented) |
| Automatic re-indexing | Pending |
| End-to-end flow (UI / API → agent → BM25 → database) | Working; LLM to be plugged in |

BM25 evaluation reported Recall@5 = 100% on 16 questions.

## Repository Structure

```text
AcadLink-AI/
├── docs/
├── data_collection/
│   ├── Mariam/
│   ├── haala/
│   ├── shahd/
│   ├── waood/
│   ├── scraper/
│   ├── scraped/
│   ├── static_text_cache/
│   ├── corpus/
│   ├── preprocessing/
│   ├── preprocessed/
│   └── DATA_LAYER.md
├── retrieval/                    BM25 retriever + agent adapter + evaluation
├── agent/                        Agentic workflow (routing, escalation, chair services)
├── integration/
│   └── engine.py                 ask(user_id, question): the single entry point used by the UI and the API
├── main.py                       FastAPI backend
├── requirements.txt              Backend requirements
├── database/
│   ├── init_db.py
│   ├── db_manager.py
│   ├── account_requests.py
│   ├── create_demo_users.py
│   ├── test_db.py
│   ├── test_knowledge.py
│   └── test_account_requests.py
├── user_interface/
│   ├── app.py
│   ├── assets/
│   ├── requirements.txt
│   └── README.md
└── .github/workflows/
```

**Knowledge data flow:**

University website and team sources → Unified corpus → Preprocessing → BM25 retrieval → Agent → answer with sources, or a request to the department chair.

## Installation

Run the following commands from the project root.

### Install dependencies

```bash
pip install -r requirements.txt -r user_interface/requirements.txt -r data_collection/scraper/requirements.txt
```

### Initialize the database

```bash
python database/init_db.py
```

### Create demo accounts

```bash
python database/create_demo_users.py
```

### Run the user interface

```bash
python -m streamlit run user_interface/app.py
```

### Run the backend

```bash
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

### API Documentation

http://127.0.0.1:8000/docs

### Try the agent from the terminal

```bash
cd agent
python run_demo.py           # scripted demo on the real data
python run_demo.py --chat    # chat with the assistant yourself
cd ..
```

### Run all tests

```bash
cd data_collection/scraper && python -m pytest -q && cd ../..
python -m pytest retrieval -q
python retrieval/evaluate.py
cd agent && python -m unittest discover -s tests && python evaluation/evaluate_routing.py && cd ..
```

### Run database tests

```bash
python database/test_db.py
python database/test_knowledge.py
python database/test_account_requests.py
```

## Current Limitations

- LLM answer generation is pending: `integration/engine.py` → `make_generator()` is the single place to plug it in.
- Streamlit currently accesses database functions directly; full API integration is pending.
- The re-indexing queue records required updates, but automatic re-indexing is pending.
- Official university authentication is not implemented.
- Local authentication is intended for the academic prototype.
- Final system integration and acceptance testing are required.

## Development Team

- Waood Alkhazaleh — وعود الخزاعلة
- Shahd Ghaffar — شهد غفار
- Hala Abu Shandi — هالة أبو شندي
- Mariam Ghazawi — مريم غزاوي

## Future Improvements

- Expanding the academic knowledge base.
- Improving retrieval and answer evaluation.
- Supporting additional academic workflows.
- Enhancing multilingual question understanding.
- Integrating with authorized university systems, subject to access and approval.
- Improving system security, usability, and scalability.

---

*This project is being developed for academic and educational purposes.*