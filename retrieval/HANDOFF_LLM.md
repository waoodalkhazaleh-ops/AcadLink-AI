# تسليم البحث (Retrieval) لمرحلة الـ LLM

هاد الملف للي رح تربط البحث بالشات (الـ LLM). البحث جاهز ومختبَر، والمطلوب منك إنك تستدعي دالة وحدة.

## 1) الاستدعاء
```python
from retrieval.retriever import Retriever

retriever = Retriever()            # مرة وحدة وقت تشغيل المنصة (بياخذ أقل من ثانية)

pack = retriever.retrieve_for_llm(question, k=5)
```
- **`category` (اختياري):** إذا تصنيف السؤال (NLP) عرف الفئة، مرّريها عشان يضيق البحث. مثال: `category="field_training"` أو قائمة فئات.
- **الفئات المتاحة:** `course_schedule`، `academic_calendar`، `faculty`، `department_leadership`، `announcements`، `fees_financial`، `study_plan`، `department_info`، `regulations`، `field_training`، `graduation_project`، `registration_admission`، `student_services`، `forms_general`، `general`.

## 2) شو بيرجع
| المفتاح | شو فيه |
|---|---|
| `has_answer` | `True`: في معلومات كافية. `False`: **ما في**، وحوّلي السؤال للـ Agent (طلب لرئيسة القسم) |
| `reason` | سبب `False` |
| `context` | **حطيه بالـ prompt كما هو.** المقاطع مرقّمة `[1]`، `[2]`... ومع كل مقطع مصدره وتاريخه وحالته |
| `sources` | قائمة المصادر بنفس الترقيم: `n`، `title`، `url`، `last_updated`، `verification_status`، `kb_id` |
| `results` | النتائج الكاملة (للتصحيح والـ logging) |

## 3) قالب Prompt مقترح
```text
أنت "السكرتير الأكاديمي" لقسم علم البيانات والذكاء الاصطناعي في جامعة آل البيت.
جاوب على سؤال الطالب بالعربي الواضح، **فقط** من المعلومات الموجودة بين <المصادر>.

القواعد:
1. كل معلومة بجوابك لازم يكون بعدها رقم مصدرها، مثل [1] أو [2].
2. اذكر تاريخ آخر تحديث للمعلومة المهمة.
3. إذا المعلومة "بانتظار المراجعة" نبّه الطالب إنها لسا مش معتمدة رسمياً.
4. إذا الجواب مش موجود بالمصادر، أو السؤال بيحتاج قرار (استثناء، موافقة، حالة خاصة)،
   ما تخمّن. اكتب بالضبط: NEEDS_HUMAN
5. لا تذكر معلومات شخصية عن الطلبة.

<المصادر>
{context}
</المصادر>

سؤال الطالب: {question}
```

## 4) منطق القرار
```text
pack = retrieve_for_llm(question)

إذا has_answer == False
    → Agent: أنشئ طلب لرئيسة القسم (حالة: جديد)

غير هيك
    answer = LLM(prompt)
    إذا answer فيه "NEEDS_HUMAN"
        → Agent: أنشئ طلب لرئيسة القسم
    غير هيك
        → اعرض الجواب، ومعه قائمة sources (الرابط + تاريخ التحديث)
```
**مهم:** `has_answer` فلتر أولي بس. ممكن البحث يلاقي مقاطع قريبة بالكلمات بس ما فيها الجواب الفعلي (مثلاً "وين مكتب الدكتور" والمكاتب مش منشورة). عشان هيك القاعدة 4 بالـ prompt ضرورية.

## 5) الأرقام (تقييم البحث على 16 سؤال، `python retrieval/evaluate.py`)
| المقياس | القيمة |
|---|---|
| Recall@1 | 88% |
| **Recall@5** | **100%** (الجواب الصح دايماً من الـ 5 اللي بيستلمهم الـ LLM) |
| MRR | 0.91 |

## 6) لما تتحدّث الداتا
```text
scraping → corpus → preprocess.py → chunks.jsonl
```
الـ Retriever بيلاحظ إنه `chunks.jsonl` تغيّر، وبيبني الفهرس من جديد لحاله. ما في إشي تعمليه.
