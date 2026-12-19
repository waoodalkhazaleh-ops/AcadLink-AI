# طبقة الـ LLM — توليد الجواب (هالة)

بتستلم سؤال الطالب، بتنادي البحث تبع وعود (`retrieval/retriever.py`)، وبتطلّع جواب بالعربي **من المصادر بس** ومع كل معلومة رقم مصدرها.
إذا ما في جواب أو السؤال بدّه قرار ← بترجّع `needs_human = True` والسؤال بيروح للـ Agent (مريم).

> هالمجلد ما بيعدّل ولا ملف من شغل وعود. بيقرأ `retrieval/` و`data_collection/preprocessed/chunks.jsonl` بس.

## 1) التجهيز (مرة وحدة)
```bash
pip install -r llm/requirements.txt
```
1. افتحي https://aistudio.google.com ← **Get API key** ← اعملي مفتاح (مجاني).
2. انسخي `llm/.env.example` وسمّي النسخة `llm/.env`، وحطي المفتاح فيها.
3. **لا ترفعي `.env` على GitHub ولا تبعتي المفتاح لحدا.** (هو أصلاً بالـ `.gitignore`.)

بدون مفتاح؟ حطي `LLM_PROVIDER=fake` بملف `.env` ← بيرجع جواب تجريبي ثابت، منيح لتجربة الواجهة.

## 2) التشغيل من الـ Terminal (من المجلد الرئيسي للمشروع)
```bash
python -m llm.answerer "مين رئيسة قسم علم البيانات"
python -m llm.answerer "مين رئيسة قسم علم البيانات" --json   # كل التفاصيل
```

## 3) الاستدعاء من الكود (شهد / مريم)
```python
from llm.answerer import answer

r = answer(question)                       # أو answer(question, category="field_training")
```
| المفتاح | شو فيه |
|---|---|
| `answer` | نص الجواب للطالب، أو `None` إذا بدّه تصعيد أو صار خطأ |
| `sources` | المصادر اللي **استشهد فيها** الجواب بس: `n`، `title`، `url`، `last_updated`، `verification_status`… (للعرض تحت الجواب) |
| `needs_human` | `True` ← حوّلي السؤال لطلب لرئيسة القسم |
| `escalation_reason` | `no_retrieval_match` (البحث ما لقى) · `model_needs_human` (النموذج كتب NEEDS_HUMAN) · `unsupported_answer` (جواب بدون مصادر أو بأرقام مصادر مش موجودة = تخمين) |
| `retrieved_sources` | كل الـ 5 اللي لقاهم البحث (لمريم تحطهم بالطلب) |
| `error` / `error_message` | `empty_question` أو `llm_error` (مشكلة اتصال بالنموذج) ← اعرضي `error_message` للطالب، و**ما في تصعيد** |
| `model` | اسم النموذج |

**منطق الواجهة باختصار:**
```text
إذا error           → اعرضي error_message
وإلا إذا needs_human → أنشئي طلب لرئيسة القسم (مريم)
غير هيك             → اعرضي answer + sources
```

## 4) التقييم
```bash
python -m llm.evaluate_llm              # كل الأسئلة
python -m llm.evaluate_llm --limit 3    # تجربة سريعة
```
- أسئلة `retrieval/eval_set.jsonl` (16): لازم يجاوب، ويستشهد، ويكون المصدر الصح من ضمن المستشهد فيهم.
- أسئلة `llm/eval_extra.jsonl` (6): لازم **يصعّد** بدل ما يخمّن (مكتب مش منشور، طلب استثناء، سؤال برا النطاق).
- النتيجة: `llm/eval_results/report.md` + `llm/eval_results/review.csv`.
  صحة الجواب نفسه بتنراجع بإيد: افتحي `review.csv` بالإكسل وعبّي عمود `human_correct`.
- الحد المجاني لـ Gemini محدود بعدد الطلبات بالدقيقة وباليوم، عشان هيك في استراحة 4 ثواني بين الأسئلة (`--sleep`).
- النتائج بتنحفظ بعد كل سؤال. إذا وقف بالنص (مثلاً خلص الحد اليومي)، بيحكيلك تكمّلي بـ `python -m llm.evaluate_llm --start <رقم>`.

## 5) الملفات
| الملف | شو فيه |
|---|---|
| `answerer.py` | دالة `answer()` وكل منطق القرار |
| `prompt.py` | قالب الـ prompt (من `retrieval/HANDOFF_LLM.md`) |
| `llm_client.py` | الاتصال بـ Gemini + النموذج الوهمي. تغيير النموذج من `.env` بس |
| `evaluate_llm.py` | التقييم |
| `eval_extra.jsonl` | أسئلة التصعيد |

## 6) ملاحظات
- `temperature = 0` عشان النموذج ما يألّف.
- بالخطة المجانية، Google ممكن تستخدم البيانات المرسلة لتحسين منتجاتها. داتا الجامعة عامة، بس **لا تبعتوا أسماء أو أرقام جامعية للطلاب ضمن السؤال**.
