"""Shared paths, constants and approved project decisions for the preprocessing pipeline.

All paths are resolved relative to the repository root, so the pipeline runs
on any machine without editing hard-coded paths.
"""
from pathlib import Path

PREPROCESSING_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = PREPROCESSING_DIR.parent
DATA_DIR = REPO_ROOT / "data_collection"

INTERIM_DIR = PREPROCESSING_DIR / "interim"
RAW_TEXT_DIR = INTERIM_DIR / "raw_text"
CLEAN_TEXT_DIR = INTERIM_DIR / "cleaned_text"
OCR_CACHE_DIR = INTERIM_DIR / "ocr_cache"
OUTPUT_DIR = PREPROCESSING_DIR / "output"
REPORTS_DIR = PREPROCESSING_DIR / "reports"

# Team members' folders inside data_collection/
MEMBERS = ["waood", "Mariam", "haala", "shahd"]

# Statuses that must never enter the knowledge base
EXCLUDED_STATUSES = {"Outdated", "Rejected"}

# Question / evaluation files: out of scope for this task
QUESTION_PATTERNS = ["questions/", "question.csv", "questions.json"]

# OS / editor files that are never data (Windows, macOS, Office lock files)
IGNORED_FILES = {"desktop.ini", "thumbs.db", ".ds_store"}
IGNORED_PREFIXES = ("~$", ".~lock", "._")

# Documentation files that describe the data but are not knowledge content
DOC_FILES = {"README.md", "DATA_QUALITY_NOTES.md", "sources.json"}

# ---------------------------------------------------------------------------
# Decisions approved by the data owner after Step 0 (2026-11-10)
# ---------------------------------------------------------------------------
# D1: Mariam's graduation_training_knowledge.* are summaries, excluded by its owner's README.
EXCLUDED_STRUCTURED = {"Mariam/graduation_training_knowledge.csv", "Mariam/graduation_training_knowledge.json"}
# D2: Pending / Conflicting documents are INCLUDED; their status travels with every chunk.
# D3: Study plans of other programs are out of scope for a DSAI-department assistant.
EXCLUDED_DOCS = {
    "shahd:SP-CYBER": "خطة تخصص آخر (الأمن السيبراني) — خارج نطاق قسم علم البيانات والذكاء الاصطناعي (القرار 3)",
    "shahd:SP-BIT": "خطة تخصص آخر (تكنولوجيا معلومات الأعمال) — خارج النطاق (القرار 3)",
    "shahd:SP-CS": "خطة تخصص آخر (علم الحاسوب) — خارج النطاق (القرار 3)",
    "shahd:SP-CIS": "خطة تخصص آخر (نظم المعلومات الحاسوبية) — خارج النطاق (القرار 3)",
    "shahd:SP-HIS": "خطة تخصص آخر (نظم المعلومات الصحية) — خارج النطاق (القرار 3)",
}
# D4: For the DSAI study plan held by two members, keep the newest print (shahd, 2026-11-09).
PREFERRED_DUPLICATE = {"keep": "shahd:SP-DSAI", "drop": "haala:doc_001",
                       "reason": "نسختان من الخطة نفسها؛ اعتُمدت الأحدث طباعةً (2026-11-09) بقرار صاحبة البيانات (القرار 4)"}

# Unified category names (member-specific labels -> one vocabulary)
CATEGORY_MAP = {
    "university_regulations": "university_regulations", "department_information": "department_information",
    "Graduation Projects": "graduation_projects", "Field Training": "field_training",
    "study_plan": "study_plans", "Study Plan": "study_plans", "registration": "academic_calendar",
    "sections": "course_sections", "Syllabus": "course_syllabi",
}

# Issuing department, so retrieval can prefer DSAI-specific documents (from members' notes).
ISSUING_DEPARTMENT = {
    "Mariam:GP-A": "computer_information_systems", "Mariam:GP-B": "computer_information_systems",
    "Mariam:GP-C": "computer_information_systems", "Mariam:GP-E": "computer_information_systems",
    "Mariam:GP-PLEDGE": "computer_information_systems", "Mariam:GP-MONTHLY": "computer_information_systems",
    "Mariam:TR-REQ-2025": "computer_information_systems", "Mariam:TR-PERIODIC-2025": "computer_information_systems",
    "Mariam:TR-SUP-2627": "computer_information_systems", "Mariam:TR-FINAL-2627": "computer_information_systems",
    "Mariam:TR-CS-REQ": "computer_science", "Mariam:TR-CS-FINAL-2018": "computer_science",
    "Mariam:GP-CS-MARKS-2425": "computer_science", "Mariam:TR-GFORM-2627": "data_science_ai",
    "Mariam:TR-INSTR-BSC": "university", "Mariam:GP-EDISCUSS-2022": "university",
    "haala:doc_002": "university", "haala:doc_003": "data_science_ai", "haala:doc_001": "data_science_ai",
    "shahd:SP-DSAI": "data_science_ai", "shahd:SYL-NLP": "data_science_ai", "shahd:SYL-DL": "data_science_ai",
    "shahd:SYL-ML": "data_science_ai",
}

# ---------------------------------------------------------------------------
# Chunking parameters (justified in README §5)
# ---------------------------------------------------------------------------
CHUNK_TARGET_MAX = 500     # preferred upper size (words) when splitting a long unit
CHUNK_HARD_MAX = 700       # a unit above this is split
CHUNK_MIN = 40             # units below this are merged with a neighbour of the same section
CHUNK_OVERLAP = 40         # words repeated when a long unit is split

OCR_DPI = 300
OCR_TEXT_LANG = "ara"        # pass 1: text
OCR_NUMBER_LANG = "ara+eng"  # pass 2: cross-check of numbers
OCR_REVIEW_THRESHOLD = 75  # mean page confidence below this -> needs_review
NEAR_DUP_THRESHOLD = 0.85  # Jaccard on word 5-gram shingles
