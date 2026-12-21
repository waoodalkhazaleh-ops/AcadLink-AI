
# AcadLink-AI

An Intelligent Academic Assistant for the Data Science and Artificial Intelligence Department.

## Overview

**AcadLink-AI** is an AI-powered academic assistant designed to facilitate communication between students of the Data Science and Artificial Intelligence Department and the department chair, who also teaches several courses.

The system aims to reduce repetitive academic inquiries, improve access to reliable academic information, and organize student requests through an interactive conversational interface.

Students can ask questions in natural language about course registration, course sections, study plans, academic requirements, graduation projects, deadlines, and other department-related matters.

The assistant provides answers based on approved academic documents and knowledge sources. When an inquiry requires a decision or human intervention, the system organizes and forwards the request to the department chair for review and response.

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
- Update the searchable knowledge base when information changes.
- Identify unanswered and frequently repeated questions.

### 5. Dashboard and Analytics
- Provide a dedicated dashboard for the department chair.
- Display frequently asked questions and unresolved inquiries.
- Identify gaps in the academic knowledge base.
- Monitor inquiry statistics and average response time.

## Proposed Technologies

The final technology stack will be determined during the system design and development phases.

- **Programming Language:** Python
- **Natural Language Processing:** NLP techniques for question understanding and classification
- **Retrieval-Augmented Generation:** RAG pipelines for knowledge-grounded responses
- **Agentic AI:** Workflow orchestration and inquiry management
- **Information Retrieval:** Semantic search and/or keyword-based retrieval
- **Database:** For managing users, inquiries, responses, and academic information
- **Backend:** API-based communication between system components
- **User Interface:** Conversational interface and administrative dashboard
- **Testing and Evaluation:** Metrics for classification, retrieval, answer reliability, and workflow effectiveness

## System Workflow

1. The student submits an academic question through the conversational interface.
2. The system processes the question and identifies its intent.
3. The system determines whether the question can be answered using the available academic knowledge base.
4. If sufficient information is available, the RAG pipeline retrieves relevant sources and generates a grounded response.
5. If the question requires a decision, clarification, or unavailable information, the system creates an inquiry for the department chair.
6. The department chair reviews the inquiry and submits a response through the administrative dashboard.
7. The system updates the inquiry status and delivers the response to the appropriate student.
8. Unanswered questions and recurring knowledge gaps can be collected for future review.

## Evaluation Plan

The system will be evaluated using appropriate metrics, including:

- **Question Classification:** Accuracy, precision, recall, and F1-score.
- **Information Retrieval:** Precision@K, Recall@K, and ranking quality.
- **Answer Quality:** Relevance, factual consistency, and support from retrieved sources.
- **Inquiry Management:** Correct routing, status tracking, and response delivery.
- **System Effectiveness:** Response time, unresolved inquiries, and knowledge coverage.

The evaluation methods and datasets will be finalized during development.

## Project Scope

The initial scope focuses on academic inquiries related to the Data Science and Artificial Intelligence Department. The system is intended to support academic communication rather than replace the department chair or make independent academic decisions.

All decisions requiring official approval remain under human supervision.

## Project Status

**Current Phase:** Data layer and retrieval completed — next: LLM answer generation (RAG) and the agent workflow.

| Stage | Status |
|---|---|
| Data collection (team, manual) | ✅ Done |
| Automated scraping of the university website | ✅ Done (scheduled every semester) |
| Unified knowledge corpus | ✅ Done |
| Preprocessing for BM25 | ✅ Done |
| BM25 retrieval + evaluation (Recall@5 = 100% on 16 questions) | ✅ Done |
| LLM answer generation with citations | ⏳ Next |
| Agent workflow + department chair dashboard | ⏳ Planned |

## Repository Structure

```text
AcadLink-AI/
├── docs/                         Project scope, requirements, user stories
├── data_collection/
│   ├── Mariam/ haala/ shahd/ waood/   Manually collected sources (one folder per member)
│   ├── scraper/                  University-website scraper + manual overrides (see scraper/README.md)
│   ├── scraped/<semester>/       Scraped data per semester (JSON + CSV + changes report)
│   ├── static_text_cache/        Extracted text for old .doc files and scanned PDFs
│   ├── corpus/                   ⭐ Unified knowledge corpus (documents.jsonl) — see DATA_LAYER.md
│   ├── preprocessing/            Arabic normalization, chunking, tokenization for BM25
│   ├── preprocessed/             chunks.jsonl — BM25-ready chunks
│   └── DATA_LAYER.md             How the data layer is built and merged
├── retrieval/                    BM25 retriever, evaluation, and the LLM hand-off guide (HANDOFF_LLM.md)
└── .github/workflows/            Scheduled scraping → corpus → preprocessing → evaluation
```

**Data flow:** `university website + team sources → corpus/documents.jsonl → preprocessed/chunks.jsonl → retrieval → LLM`

## Team

Developed by a team of four students as an academic AI project.

## Future Improvements

Potential future improvements may include:

- Expanding the academic knowledge base.
- Improving retrieval and answer evaluation.
- Supporting additional academic workflows.
- Enhancing multilingual question understanding.
- Integrating with authorized university systems, subject to access and approval.

---

*This project is being developed for academic and educational purposes.*
