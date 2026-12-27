# AcadLink-AI

مساعد أكاديمي لطلبة قسم علم البيانات والذكاء الاصطناعي في جامعة آل البيت. يسأل الطالب بلهجته، فيجيبه النظام من وثائق الجامعة الرسمية مع المصدر. وما يخص القسم وليس في الوثائق، أو يحتاج قراراً، يصل إلى رئيسة القسم. وما يخص جهة أخرى يدل الطالب عليها.

## التشغيل

يحتاج Python 3.11 أو أحدث.

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python -m database.seed
python run.py
```

ثم افتحي <http://127.0.0.1:8000>.

- ضعي مفتاح Gemini في `.env` (من <https://aistudio.google.com/apikey>) قبل `run.py`. ملف `.env` لا يُرفع على GitHub.
- `database.seed` ينشئ `student1` و`student2` (كلمة المرور `DEMO_PASSWORD`) وحساب رئيسة القسم `suhaila` (كلمة المرور `CHAIR_PASSWORD`)، وكل تشغيل بيرجّع كلمات المرور لقيم `.env`. وينشئ `admin` مرة واحدة (`ADMIN_PASSWORD`، أو `DEMO_PASSWORD` إذا فاضي).
- **بلا مفتاح** يعمل النظام أيضاً: ينقل نص المصدر كما هو بدل صياغته، ويحوّل أكثر.

## كيف يعمل

```text
سؤال ← وكيل الفهم ← رد محفوظ؟ ← البحث BM25 ← وكيل الجواب ← التحقق ← جواب مع المصدر
           │                         ↑              │ غير كافٍ     │ مرفوض
           │                         └── مرة واحدة ─┘             ↓
           │                                        التوجيه: من المسؤول؟
           │                                   القسم │   جهة أخرى │   غير واضح │
           ├── قرار شخصي ──────────────→ رئيسة القسم   ندل عليها   الطالب يقرر
           ├── الوصول إلى مدرّس ← دليل المدرّسين: إيميله ومحاضراته
           └── تحية أو خارج النطاق ← رد مباشر     تعطل Gemini ← اعتذار بلا تحويل
```

| الجزء | الملف | يستعمل نموذجاً؟ |
|---|---|---|
| وكيل الفهم | `agent/understanding.py` | نعم |
| المنسّق | `agent/orchestrator.py` | لا |
| البحث | `retrieval/search.py` | لا |
| وكيل الجواب | `llm/answer_agent.py` | نعم |
| التحقق | `llm/verifier.py` | لا |
| التوجيه: من المسؤول عن الجواب؟ | `agent/routing.py` | لا |
| التحويل وربط المكرر | `agent/escalation.py`، `agent/similarity.py` | لا |

كل جواب معه "كيف وصلنا لهذا؟"، ويعرض خطوات الوكلاء لذلك السؤال.

## المجلدات

| المجلد | المسؤولة | المحتوى |
|---|---|---|
| `scraper/`، `data/` | وعود | الجمع والبيانات |
| `retrieval/` | وعود | المعالجة العربية، والتقطيع، وBM25 |
| `shared/` | وعود | الأشكال المتفق عليها وأمثلتها |
| `llm/`، `evaluation/` | هالة | Gemini، والجواب، والتحقق، والتقييم |
| `agent/` | مريم | الفهم، والمنسّق، والتحويل |
| `app/`، `database/` | شهد | الواجهة والجداول الأربعة |

## الاختبارات والتقييم

```bat
python -m pytest tests -q
cd scraper && python -m pytest -q && cd ..
python -m evaluation.retrieval_methods
python -m evaluation.system
```

النتائج في `evaluation/results/`. لتجربة نموذج Embeddings حقيقي (لابتوب أو Kaggle): `pip install sentence-transformers` ثم أعيدي الأمر الثالث.

## تحديث البيانات

```bat
python scraper/run_scraper.py
python scraper/import_manual.py
python scraper/run_scraper.py --kb-only
python data/review_sheet.py
python -m retrieval.chunker
```

`import_manual.py` يلزم فقط إذا أُخذ مصدر يدوياً. بعده أعيدي تشغيل `run.py`. التفاصيل في `data/README.md`.

## وثائق

- `docs/data-audit.md`: ما وُجد في البيانات وما أُصلح
- `docs/design-system.md`: نظام التصميم وتدقيق الواجهة
- `docs/MICROSOFT_LOGIN.md`: الدخول بحساب مايكروسوفت الجامعي (اختياري)
- `docs/DEPLOY.md`: نشر الموقع على Render مع قاعدة بيانات Neon تحفظ الحسابات والطلبات
