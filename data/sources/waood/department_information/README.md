# مجموعة بيانات معلومات القسم
# Department Information Dataset

> **المسؤولة عن الجمع:** Waood
> **القسم:** قسم علم البيانات والذكاء الاصطناعي — كلية الأمير الحسين بن عبدالله الثاني لتكنولوجيا المعلومات — جامعة آل البيت
> **تاريخ جمع البيانات:** 2026-11-05 · **آخر تحديث:** 2026-11-10
> **سجل المصادر:** [`sources.json`](sources.json)

---

## 1. الهدف | Purpose

تجمع هذه المجموعة المعلومات التعريفية والتنظيمية عن **قسم علم البيانات والذكاء الاصطناعي** وبرنامج البكالوريوس الذي يقدمه، لتكون مصدرًا يستند إليه نظام **AcadLink-AI** عند الإجابة عن أسئلة الطلبة من نوع:

- ما رؤية القسم ورسالته وأهدافه؟ وما الفرق بينها وبين رؤية البرنامج وأهدافه؟
- من رئيسة القسم ومن أعضاء هيئة التدريس؟
- من يرأس لجنة معينة أو ينسق مشاريع التخرج أو التدريب الميداني؟
- ما المختبرات والمرافق المتاحة؟
- كيف أتواصل مع القسم؟

هذه المجموعة **لا تحتوي** على الأنظمة والتعليمات الجامعية؛ فتلك موثقة في مجلد مستقل: `../university_regulations/`.

## 2. نوع البيانات | Data Type

البيانات هنا **ملفات Markdown منظمة** نُقل نصها من صفحات الموقع الرسمي لجامعة آل البيت، وأكدت المسؤولة عن الجمع صحتها. جميع الملفات بحالة `Verified`.

| نوع المعلومة | أمثلة | مصدرها |
|---|---|---|
| معلومات تعريفية | اسم القسم، الكلية، تاريخ الاستحداث، النبذة | الموقع الرسمي |
| رؤية ورسالة وأهداف | للقسم وللبرنامج كلٌ على حدة | الموقع الرسمي |
| ملف البرنامج | الساعات المعتمدة، سنة الإطلاق، الاعتماد، مجالات العمل | الموقع الرسمي |
| الأشخاص والحوكمة | أعضاء هيئة التدريس، اللجان، المنسقون، رئيسة القسم | الموقع الرسمي + تأكيد المسؤولة عن الجمع |
| المرافق | مختبرات الكلية وتجهيزاتها ومشرفوها | الموقع الرسمي (على مستوى الكلية) |
| التواصل | هاتف الجامعة، البريد العام، بريد رئيسة القسم | الموقع الرسمي + منصة Moodle |

## 3. تنظيم المجلد | Folder Structure

```text
department_information/
├── README.md                                  # هذا الملف
├── sources.json                               # سجل المصادر (17 سجلًا)
├── contact/
│   └── department_contact_information.md      # معلومات التواصل (الجامعة + رئيسة القسم)
├── facilities/
│   └── faculty_laboratories_and_facilities.md # مختبرات ومرافق الكلية
├── general/
│   ├── department_overview.md                 # نبذة عن القسم
│   ├── department_vision_mission.md           # رؤية القسم ورسالته
│   ├── department_objectives_and_values.md    # أهداف القسم
│   ├── program_profile.md                     # الملف التعريفي للبرنامج
│   ├── program_vision_mission.md              # رؤية البرنامج ورسالته
│   └── program_objectives.md                  # الأهداف التعليمية للبرنامج (PEOs)
└── people_and_governance/
    ├── department_head.md                     # رئيسة القسم
    ├── department_faculty_members.md          # أعضاء هيئة التدريس (5)
    └── department_committees.md               # اللجان والمنسقون
```

### خريطة الملفات والمصادر

| الملف | المصدر/المصادر في `sources.json` | الحالة |
|---|---|---|
| `general/department_overview.md` | DEPT-SRC-001 | Verified |
| `general/department_vision_mission.md` | DEPT-SRC-001 | Verified |
| `general/department_objectives_and_values.md` | DEPT-SRC-002 | Verified |
| `general/program_objectives.md` | DEPT-SRC-003 | Verified |
| `general/program_profile.md` | DEPT-SRC-004 | Verified |
| `general/program_vision_mission.md` | DEPT-SRC-004 | Verified |
| `people_and_governance/department_committees.md` | DEPT-SRC-005 | Verified |
| `people_and_governance/department_faculty_members.md` | DEPT-SRC-006 إلى DEPT-SRC-011، DEPT-SRC-016 | Verified |
| `people_and_governance/department_head.md` | DEPT-SRC-008، DEPT-SRC-016 | Verified |
| `facilities/faculty_laboratories_and_facilities.md` | DEPT-SRC-012، DEPT-SRC-013، DEPT-SRC-014 | Verified |
| `contact/department_contact_information.md` | DEPT-SRC-017، DEPT-SRC-018 | Verified |

## 4. صيغة ملفات Markdown | File Format

كل ملف يبدأ بـ **front-matter** (YAML) يحمل بيانات المصدر، ثم المحتوى فقط:

```markdown
---
source_ids: [DEPT-SRC-001]
source_url: https://...
source_authority: جامعة آل البيت
collection_date: 2026-11-05
language: ar
verification_status: Verified
---

# عنوان الملف بالعربية

## 1. القسم الأول
...
```

- عنوان H1 واحد بالعربية، والأقسام بعناوين `##` مرقمة بالعربية.
- بيانات المصدر **لا تُكتب داخل المتن**؛ مكانها الـ front-matter و`sources.json` فقط، حتى لا تدخل في نص الأجزاء المفهرسة.
- عند وجود أكثر من رابط يُستخدم `source_urls` (قائمة) بدل `source_url`.
- المعلومات غير المتوفرة تُكتب صراحة في المتن (مثل "غير متوفر")، ليتمكن النظام من الإجابة بأنها غير متوفرة.

## 5. مصادر البيانات | Data Sources

يُسجَّل نوع المصدر في الحقل `source_type` في `sources.json`:

| `source_type` | المعنى | عدد السجلات |
|---|---|---|
| `official_university_website` | صفحة على موقع جامعة آل البيت (`aabu.edu.jo` أو `web2.aabu.edu.jo`) | 15 |
| `collector_confirmed` | معلومة أكدتها المسؤولة عن الجمع (رئاسة القسم الحالية) | 1 |
| `university_lms_account` | معلومة من حساب على منصة Moodle الجامعية | 1 |

## 6. صيغة سجل المصدر | Source Record Schema

يلتزم `sources.json` بحقول الدليل الموحد في `data_collection/README.md`، مع حقول إضافية لأن المصادر هنا صفحات ويب وليست ملفات:

| الحقل | الوصف |
|---|---|
| `document_id` | معرف فريد بصيغة `DEPT-SRC-NNN` |
| `document_title` | عنوان الصفحة أو وصف المصدر |
| `category` | دائمًا `department_information` |
| `subcategory` | مثل `department_overview`، `committees`، `faculty_profile`، `facilities`، `contact` |
| `source_type` | انظر القسم 5 |
| `source_authority` | الجهة صاحبة المصدر، أو `null` |
| `source_url` | الرابط الأصلي، أو `null` إن لم يُسجَّل |
| `supported_files` | ملفات Markdown التي يدعمها المصدر (مسارات نسبية من `department_information/`) |
| `information_supported` | المعلومات التي يدعمها المصدر تحديدًا |
| `publication_date` / `last_updated` | تاريخ النشر/آخر تحديث للصفحة إن ظهر فيها، وإلا `null` |
| `collection_date` | تاريخ الاطلاع على المصدر وجمعه |
| `academic_year` | السنة الجامعية إن وُجدت، وإلا `null` |
| `language` | لغة النص المجموع (`ar`) |
| `verification_status` | `Pending` / `Verified` / `Outdated` / `Conflicting` / `Rejected` |
| `notes` | ملاحظات على نطاق المعلومة |

## 7. إضافة معلومات جديدة | Adding New Information

1. حدِّد الملف المناسب حسب المجلد (`general`، `people_and_governance`، `facilities`، `contact`). أنشئ ملفًا جديدًا فقط إذا كان الموضوع لا يناسب أي ملف قائم.
2. اكتب المعلومة كما وردت في المصدر دون إضافة أو تفسير، وحدّث الـ front-matter في رأس الملف (القسم 4).
3. أضف سجلًا جديدًا في `sources.json` بالرقم التالي (`DEPT-SRC-019`...)، واربطه بالملف في `supported_files`.

## 8. قواعد التسمية والتنظيم | Naming Rules

- أسماء الملفات بالإنجليزية، بأحرف صغيرة، والكلمات مفصولة بشرطة سفلية: `department_vision_mission.md`.
- يبدأ اسم الملف بنطاقه: `department_` لما يخص القسم، `program_` لما يخص البرنامج الأكاديمي، `faculty_` لما يخص الكلية.
- **لا تُدمج** معلومات القسم مع معلومات البرنامج، ولا معلومات الكلية مع معلومات القسم.
- التواريخ في `sources.json` والـ front-matter بصيغة `YYYY-MM-DD`.

## 9. ملاحظات لاستخدام البيانات في RAG

1. **التقطيع (Chunking):** قسِّم كل ملف حسب عناوينه (`##`)، وأرفق بكل جزء بيانات الـ front-matter (`source_ids`، `verification_status`، `collection_date`) واسم الملف ونطاقه (قسم/برنامج/كلية).
2. **لا تخلط القسم بالبرنامج:** رؤية القسم وأهدافه تختلف عن رؤية البرنامج وأهدافه؛ يجب أن يحدد الجواب أيهما يقصد.
3. **المرافق:** معلومات المختبرات على مستوى الكلية؛ لا يجوز للنظام أن يقول إن مختبرًا ما تابع للقسم.
4. **المعلومات غير المتوفرة:** (أوقات الدوام، رقم هاتف القسم، أوقات المختبرات، قيم القسم) يجيب النظام بأنها غير متوفرة ويحيل إلى القسم، لا أن يخمن.
5. **الأسئلة التي تحتاج قرارًا:** تُحوَّل إلى رئيسة القسم حسب تصميم النظام، ولا يجيب عنها النظام من هذه البيانات.
6. **التحديث الدوري:** بيانات الأشخاص (رئاسة القسم، اللجان، أعضاء الهيئة التدريسية) تتغير؛ يُنصح بمراجعتها في بداية كل فصل دراسي.
