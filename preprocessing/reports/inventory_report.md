# تقرير الجرد — الخطوة 0 | Inventory Report

> مولَّد تلقائيًا بواسطة `src/inventory.py`. لا تعدّله يدويًا؛ أعد تشغيل الـ pipeline.

## 1. ملخص لكل عضوة

| العضوة | كل الملفات | قاعدة معرفة | مُهيكلة | مستبعد | توثيق | صفحات PDF (معرفة) |
|---|---|---|---|---|---|---|
| waood | 32 | 26 | 0 | 1 | 5 | 92 |
| Mariam | 29 | 16 | 0 | 11 | 2 | 1 |
| haala | 6 | 3 | 0 | 2 | 1 | 9 |
| shahd | 11 | 9 | 0 | 0 | 2 | 19 |
| **المجموع** | **78** | **54** | **0** | **14** | **10** | **121** |

## 2. طريقة الاستخراج لكل وثيقة معرفة

| العضوة | الملف | النوع | `document_id` | الحالة | الطريقة | الدليل |
|---|---|---|---|---|---|---|
| waood | `department_contact_information.md` | md | DEPT-SRC-017, DEPT-SRC-018 | Verified | `markdown` |  |
| waood | `faculty_laboratories_and_facilities.md` | md | DEPT-SRC-012, DEPT-SRC-013, DEPT-SRC-014 | Verified | `markdown` |  |
| waood | `department_objectives_and_values.md` | md | DEPT-SRC-002 | Verified | `markdown` |  |
| waood | `department_overview.md` | md | DEPT-SRC-001 | Verified | `markdown` |  |
| waood | `department_vision_mission.md` | md | DEPT-SRC-001 | Verified | `markdown` |  |
| waood | `program_objectives.md` | md | DEPT-SRC-003 | Verified | `markdown` |  |
| waood | `program_profile.md` | md | DEPT-SRC-004 | Verified | `markdown` |  |
| waood | `program_vision_mission.md` | md | DEPT-SRC-004 | Verified | `markdown` |  |
| waood | `department_committees.md` | md | DEPT-SRC-005 | Verified | `markdown` |  |
| waood | `department_faculty_members.md` | md | DEPT-SRC-006, DEPT-SRC-007, DEPT-SRC-008, DEPT-SRC-009, DEPT-SRC-010, DEPT-SRC-011, DEPT-SRC-016 | Verified | `markdown` |  |
| waood | `department_head.md` | md | DEPT-SRC-008, DEPT-SRC-016 | Verified | `markdown` |  |
| waood | `bachelor_degree_instructions_2024.pdf` | pdf | REG-013 | Verified | `ocr` | sources.json: partial_corruption (swapped ligatures) |
| waood | `computerized_exams_instructions_2019.pdf` | pdf | REG-003 | Verified | `direct+ligature_repair` | 106 lam-alef artifacts in first pages |
| waood | `extracurricular_incentives_instructions_2009.doc` | doc | REG-004 | Verified | `libreoffice` |  |
| waood | `fee_refund_and_crediting_foundations_2025.pdf` | pdf | REG-001 | Verified | `ocr` | sources.json: severe_corruption (glyph substitution) |
| waood | `masters_scholarships_instructions_2016.pdf` | pdf | REG-009 | Verified | `ocr` | sources.json: partial_corruption (swapped ligatures) |
| waood | `preprocessing.code-workspace` | code-workspace |  |  | `unknown` |  |
| waood | `student_clubs_instructions_2024.pdf` | pdf | REG-002 | Verified | `ocr` | sources.json: partial_corruption (swapped ligatures) |
| waood | `student_council_instructions.pdf` | pdf | REG-012 | Verified | `ocr` | sources.json: severe_corruption (glyph substitution) |
| waood | `student_discipline_bylaw_72_2000.pdf` | pdf | REG-014 | Verified | `ocr` | sources.json: severe_corruption (glyph substitution) |
| waood | `student_fund_bylaw_75_1998.pdf` | pdf | REG-015 | Verified | `ocr` | sources.json: partial_corruption (swapped ligatures) |
| waood | `student_fund_grants_loans_employment_instructions.pdf` | pdf | REG-007 | Verified | `ocr` | sources.json: severe_corruption (glyph substitution) |
| waood | `student_housing_instructions_1994.pdf` | pdf | REG-006 | Verified | `ocr` | sources.json: severe_corruption (glyph substitution) |
| waood | `student_name_correction_instructions_2008.pdf` | pdf | REG-010 | Verified | `ocr` | sources.json: severe_corruption (glyph substitution) |
| waood | `student_trips_instructions_2017.pdf` | pdf | REG-005 | Verified | `ocr` | sources.json: severe_corruption (glyph substitution) |
| waood | `students_with_disabilities_services_instructions_2022.pdf` | pdf | REG-011 | Verified | `ocr` | sources.json: severe_corruption (glyph substitution) |
| Mariam | `form_A_project_proposal.doc` | doc | GP-A | Verified | `libreoffice` |  |
| Mariam | `form_B_project_discussion_postponement.doc` | doc | GP-B | Verified | `libreoffice` |  |
| Mariam | `form_C_supervisor_final_report.doc` | doc | GP-C | Verified | `libreoffice` |  |
| Mariam | `form_E_project_weekly_followup.doc` | doc | GP-E | Verified | `libreoffice` |  |
| Mariam | `graduation_project_cs_marks_sheet_2024_2025.pdf` | pdf | GP-CS-MARKS-2425 | Pending | `ocr` | letters dropped (presentation-form glyphs) |
| Mariam | `graduation_project_electronic_discussion_framework_2022.docx` | docx | GP-EDISCUSS-2022 | Verified | `python-docx` |  |
| Mariam | `graduation_project_monthly_report.doc` | doc | GP-MONTHLY | Verified | `libreoffice` |  |
| Mariam | `graduation_project_pledge.doc` | doc | GP-PLEDGE | Verified | `libreoffice` |  |
| Mariam | `training_bachelor_field_training_instructions.docx` | docx | TR-INSTR-BSC | Verified | `python-docx` |  |
| Mariam | `training_cs_dept_approval_request_901498.doc` | doc | TR-CS-REQ | Verified | `libreoffice` |  |
| Mariam | `training_cs_dept_final_report_company_2018.doc` | doc | TR-CS-FINAL-2018 | Pending | `libreoffice` |  |
| Mariam | `training_dsai_requirements_google_form_2026_2027.md` | md | TR-GFORM-2627 | Pending | `markdown` |  |
| Mariam | `training_final_evaluation_2026_2027.docx` | docx | TR-FINAL-2627 | Conflicting | `python-docx` |  |
| Mariam | `training_official_approval_request_2025.doc` | doc | TR-REQ-2025 | Conflicting | `libreoffice` |  |
| Mariam | `training_periodic_report_2025.docx` | docx | TR-PERIODIC-2025 | Pending | `python-docx` |  |
| Mariam | `training_supervisor_approval_systems_dept_2026_2027.docx` | docx | TR-SUP-2627 | Verified | `python-docx` |  |
| haala | `academic_calendar.pdf` | pdf | doc_002 | Verified | `ocr` | no text layer (image-only pages) |
| haala | `data_science_ai_study_plan_2026.pdf` | pdf | doc_001 | Verified | `direct+ligature_repair` | 35 lam-alef artifacts in first pages |
| haala | `dsai_course_sections_2026_2027_sem1.pdf` | pdf | doc_003 | Verified | `direct+ligature_repair` | 13 lam-alef artifacts in first pages |
| shahd | `study_plan_business_it_2026_2027.pdf` | pdf | SP-BIT | Pending | `direct+ligature_repair` | 39 lam-alef artifacts in first pages |
| shahd | `study_plan_computer_information_systems_2026_2027.pdf` | pdf | SP-CIS | Pending | `direct+ligature_repair` | 31 lam-alef artifacts in first pages |
| shahd | `study_plan_computer_science_2026_2027.pdf` | pdf | SP-CS | Pending | `direct+ligature_repair` | 33 lam-alef artifacts in first pages |
| shahd | `study_plan_cyber_security_2026_2027.pdf` | pdf | SP-CYBER | Pending | `direct+ligature_repair` | 37 lam-alef artifacts in first pages |
| shahd | `study_plan_data_science_ai_2026_2027.pdf` | pdf | SP-DSAI | Pending | `direct+ligature_repair` | 35 lam-alef artifacts in first pages |
| shahd | `study_plan_health_information_systems_2026_2027.pdf` | pdf | SP-HIS | Pending | `direct+ligature_repair` | 31 lam-alef artifacts in first pages |
| shahd | `syllabus_deep_learning_2026_2027.docx` | docx | SYL-DL | Pending | `python-docx` |  |
| shahd | `syllabus_machine_learning_2026_2027.pdf` | pdf | SYL-ML | Pending | `direct+ligature_repair` | 5 lam-alef artifacts in first pages |
| shahd | `syllabus_nlp_2026_2027.docx` | docx | SYL-NLP | Pending | `python-docx` |  |

**توزيع الطرق:** `direct+ligature_repair`: 10، `libreoffice`: 10، `markdown`: 12، `ocr`: 14، `python-docx`: 7، `unknown`: 1

## 3. الملفات المستبعدة والمُهيكلة

| الملف | التصنيف | السبب |
|---|---|---|
| `waood/university_regulations/documents/student_fund_grants_loans_employment_instructions_old.docx` | مستبعد | حالة Outdated/Rejected |
| `Mariam/documents/training_cs_dept_approval_request_2017_901499.doc` | مستبعد | حالة Outdated/Rejected |
| `Mariam/evidence/training_form_section2_steps_2026-09-23.jpg` | مستبعد | صورة إثبات للمصدر — لا تُفهرس |
| `Mariam/evidence/training_form_section3_required_conditions_2026-09-23.jpg` | مستبعد | صورة إثبات للمصدر — لا تُفهرس |
| `Mariam/evidence/training_form_section4_rejection_conditions_2026-09-23.jpg` | مستبعد | صورة إثبات للمصدر — لا تُفهرس |
| `Mariam/evidence/training_form_section5_dsai_examples_2026-09-23.jpg` | مستبعد | صورة إثبات للمصدر — لا تُفهرس |
| `Mariam/graduation_training_knowledge.csv` | مستبعد | معرفة مُهيكلة مسبقًا (ملخصات) — مستبعدة حسب README صاحبتها (القرار 1) |
| `Mariam/graduation_training_knowledge.json` | مستبعد | معرفة مُهيكلة مسبقًا (ملخصات) — مستبعدة حسب README صاحبتها (القرار 1) |
| `Mariam/questions/graduation_training_QA.csv` | مستبعد | ملف أسئلة — خارج نطاق المهمة |
| `Mariam/questions/graduation_training_QA.json` | مستبعد | ملف أسئلة — خارج نطاق المهمة |
| `Mariam/questions/graduation_training_QA.md` | مستبعد | ملف أسئلة — خارج نطاق المهمة |
| `Mariam/questions/README.md` | مستبعد | ملف أسئلة — خارج نطاق المهمة |
| `haala/question.csv` | مستبعد | ملف أسئلة — خارج نطاق المهمة |
| `haala/questions.json` | مستبعد | ملف أسئلة — خارج نطاق المهمة |

## 4. مشاكل الربط مع sources.json

- `waood/university_regulations/documents/preprocessing.code-workspace`: ملف بلا سجل في sources.json

## 5. مقاييس طبقة النص في ملفات PDF

| الملف | صفحات | حرف/صفحة | كلمات عربية | نسبة الكلمات الشائعة | نسبة اللاتيني | أخطاء لام-ألف | presentation forms |
|---|---|---|---|---|---|---|---|
| `bachelor_degree_instructions_2024.pdf` | 28 | 2904 | 686 | 0.099 | 0.0 | 85 | 0 |
| `computerized_exams_instructions_2019.pdf` | 4 | 3958 | 1164 | 0.186 | 0.001 | 106 | 0 |
| `fee_refund_and_crediting_foundations_2025.pdf` | 3 | 2344 | 681 | 0.051 | 0.0 | 33 | 0 |
| `masters_scholarships_instructions_2016.pdf` | 6 | 3259 | 899 | 0.171 | 0.0 | 18 | 0 |
| `student_clubs_instructions_2024.pdf` | 5 | 2938 | 774 | 0.099 | 0.0 | 99 | 0 |
| `student_council_instructions.pdf` | 9 | 2463 | 601 | 0.11 | 0.0 | 26 | 0 |
| `student_discipline_bylaw_72_2000.pdf` | 7 | 2522 | 697 | 0.098 | 0.0 | 31 | 0 |
| `student_fund_bylaw_75_1998.pdf` | 2 | 1950 | 264 | 0.182 | 0.0 | 2 | 0 |
| `student_fund_grants_loans_employment_instructions.pdf` | 7 | 2744 | 679 | 0.093 | 0.0 | 20 | 0 |
| `student_housing_instructions_1994.pdf` | 5 | 2021 | 552 | 0.196 | 0.0 | 15 | 0 |
| `student_name_correction_instructions_2008.pdf` | 2 | 2322 | 455 | 0.108 | 0.0 | 7 | 0 |
| `student_trips_instructions_2017.pdf` | 3 | 2568 | 700 | 0.06 | 0.0 | 24 | 0 |
| `students_with_disabilities_services_instructions_2022.pdf` | 11 | 2239 | 620 | 0.055 | 0.01 | 42 | 0 |
| `graduation_project_cs_marks_sheet_2024_2025.pdf` | 1 | 674 | 30 | 0.033 | 0.0 | 0 | 24 |
| `academic_calendar.pdf` | 5 | 0 | 0 | 0.0 | 0.0 | 0 | 0 |
| `data_science_ai_study_plan_2026.pdf` | 2 | 7152 | 508 | 0.081 | 0.058 | 35 | 0 |
| `dsai_course_sections_2026_2027_sem1.pdf` | 2 | 4372 | 253 | 0.032 | 0.193 | 13 | 0 |
| `study_plan_business_it_2026_2027.pdf` | 2 | 7638 | 536 | 0.088 | 0.057 | 39 | 0 |
| `study_plan_computer_information_systems_2026_2027.pdf` | 2 | 7287 | 507 | 0.087 | 0.059 | 31 | 0 |
| `study_plan_computer_science_2026_2027.pdf` | 2 | 7132 | 489 | 0.088 | 0.059 | 33 | 0 |
| `study_plan_cyber_security_2026_2027.pdf` | 2 | 7069 | 501 | 0.092 | 0.058 | 37 | 0 |
| `study_plan_data_science_ai_2026_2027.pdf` | 2 | 7056 | 493 | 0.091 | 0.058 | 35 | 0 |
| `study_plan_health_information_systems_2026_2027.pdf` | 2 | 7484 | 550 | 0.095 | 0.053 | 31 | 0 |
| `syllabus_machine_learning_2026_2027.pdf` | 7 | 4536 | 138 | 0.022 | 0.767 | 5 | 0 |
