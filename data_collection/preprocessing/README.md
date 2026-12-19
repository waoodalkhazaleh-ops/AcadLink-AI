# الـ Preprocessing للـ BM25

## التشغيل (من مجلد المشروع الرئيسي)
```powershell
.\data_collection\scraper\.venv\Scripts\python.exe data_collection\preprocessing\preprocess.py
.\data_collection\scraper\.venv\Scripts\python.exe data_collection\preprocessing\bm25_search.py "مين رئيسة قسم علم البيانات"
```

## الملفات
| الملف | شو بيعمل |
|---|---|
| `arabic_text.py` | دالة `preprocess(text)`: بتوحّد الحروف، وبتقسّم النص لكلمات، وبتحذف كلمات التوقف، وبتعمل تجذيع خفيف. **نفس الدالة للوثائق ولسؤال الطالب** |
| `preprocess.py` | بيقرأ `corpus/documents.jsonl` وبيطلّع `preprocessed/chunks.jsonl` |
| `bm25_search.py` | تجربة بحث BM25 سريعة (بدون مكتبات خارجية) |

## الخطوات بالترتيب
1. **الفلترة:** بناخذ بس اللي `effective_status` إلها `Verified` أو `Pending`.
2. **التنظيف:** بنشيل ترويسات YAML، وسطور الـ metadata، والروابط، ورموز markdown.
3. **التقطيع (chunking):** أي نص أطول من 300 كلمة بنقسمه على الفقرات، مع تداخل 50 كلمة بين المقاطع.
4. **التوحيد (normalization):** أ إ آ ← ا، ى ← ي، ة ← ه، ؤ ← و، ئ ← ي، وبنحذف التشكيل والتطويل، والأرقام الهندية بتصير أرقام عادية.
5. **التقسيم لكلمات (tokenization):** كلمة عربية، أو إنجليزية، أو رقم.
6. **حذف كلمات التوقف (stopwords).**
7. **التجذيع الخفيف (light stemming):** بنشيل "ال"، و"وال"، و"بال"، و"لل"، وآخر الكلمة "ات" و"ة". إذا بدك تشغّليه بدون تجذيع، استخدمي `--no-stem`.
8. **العنوان:** بنضيفه للكلمات عشان يقوّي البحث، بس ما بنضيفه للنص المعروض.

## شكل المقطع بـ `chunks.jsonl`
| الحقل | شو هو |
|---|---|
| `chunk_id` | رقم المقطع |
| `kb_id` | رقم الوحدة الأصلية |
| `title` و `text` | للعرض للطالب |
| `tokens` | **مدخل الـ BM25** |
| `category` | الفئة |
| `source_url` و `last_updated` | للاستشهاد بالمصدر |
| `effective_status` | حالة الوحدة |
