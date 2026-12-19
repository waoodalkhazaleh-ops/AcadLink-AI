# قاموس البيانات — corpus/documents.jsonl

كل سطر = وحدة معرفة (JSON). الحقول:

| الحقل | المعنى |
|---|---|
| kb_id | معرّف ثابت للوحدة (يبقى نفسه بين التشغيلات طالما المصدر نفسه) |
| origin | `scraped` من موقع الجامعة تلقائياً · `manual_override` تصحيح الفريق · `team_static` داتا الفريق اليدوية |
| category / category_ar | التصنيف الموحّد (انظري taxonomy.py) |
| subcategory | تصنيف فرعي من المصدر |
| tags | تصنيفات ثانوية (مثلاً تعليمات تخص التدريب الميداني: category=regulations, tags=[field_training]) |
| granularity | `record` سجل واحد (شعبة، حدث، عضو) · `group` مجموعة (مجموعة خطة) · `document` ملف كامل · `chunk` مقطع كتبه الفريق · `qa` جواب القسم على سؤال |
| freshness | `dynamic` يتغيّر كل فصل · `static` ثابت نسبياً |
| title / text | العنوان والنص العربي الجاهز للـ preprocessing |
| text_status | `ok` · `from_cache` (تحويل .doc أو OCR محفوظ) · `needs_conversion` · `needs_ocr` · `missing_file` · `metadata_only` |
| text_method / text_quality | طريقة استخراج النص وجودته (`good` / `low` للـ OCR) |
| char_count | طول النص |
| source_url / source_authority | المصدر الرسمي (لذكره في الجواب) |
| publication_date / last_updated / collection_date | تواريخ النشر والتحديث والجمع (لذكر "تاريخ التحديث" في الجواب) |
| academic_year / term | السنة الجامعية / الفصل (مثل 2026-2027_S2) |
| verification_status | الحالة الأصلية: Verified · Pending · Conflicting · Outdated |
| effective_status | **الحالة اللي تعتمدها المنصة**: Verified · Pending · Superseded · Duplicate · Conflicting · Outdated |
| status_reason | سبب الحالة (مثلاً ليش Superseded) |
| file_path / file_sha256 | الملف الأصلي وبصمته |
| record_key / document_id | مفاتيح الربط مع المصدر |
| owner / dataset | الجهة (عضوة الفريق أو الموقع) ومجموعة البيانات |
| notes | ملاحظات (تعارض، تصحيح يدوي، مشاكل استخراج) |
| content_hash | بصمة المحتوى (لكشف التغيير) |

## قاعدة الاستخدام في المنصة
- **ادخلي للفهرس:** `effective_status ∈ {Verified, Pending}` و `char_count > 0`.
- **اعرضي Verified مباشرة، و Pending مع علامة "غير مُتحقق منه".**
- **بكل جواب اذكري:** `source_url` + `last_updated` (أو `collection_date`).
- Superseded/Duplicate/Outdated: لا تدخل الفهرس (محفوظة للأرشيف والتتبع فقط).

## questions.jsonl
| الحقل | المعنى |
|---|---|
| question_id, question | السؤال كما كتبه الطلبة |
| intent / intent_ar | التصنيف (لتدريب نموذج تصنيف الأسئلة — NLP) |
| answer, answer_status | الجواب المتوفر وحالته: answered · partial · unavailable · conflicting · unanswered |
| needs_human | هل السؤال بطبيعته يحتاج قرار بشري (→ الـ Agent يحوّله لرئيسة القسم) |
| expected_source | `scraping` (المعلومة متاحة بالموقع) · `department` (لازم تنطلب من القسم) |
