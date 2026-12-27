# نشر الموقع على الإنترنت (Render + Neon)

| الجزء | وين | ليش |
|---|---|---|
| السيرفر (Flask) | **Render**، نسخة Free | بيشغّل `run.py` مباشرة من GitHub |
| قاعدة البيانات | **Neon** (Postgres)، نسخة Free | Render المجاني بيمسح ملفاته كل ما ينام، فالحسابات والطلبات لازم تكون برّا |
| الدخول بمايكروسوفت | **Microsoft Entra ID** مباشرة | اختياري، الشرح في `MICROSOFT_LOGIN.md` |

الوثائق (`data/`) بتضل ملفات جوا المشروع، وما بتنحط بقاعدة البيانات.
بدون `DATABASE_URL` المشروع بيضل يشتغل على ملف SQLite زي قبل، فما في إشي بيتغير على اللابتوب.

## 1. Neon
1. سجلي على <https://neon.com> ← New Project (اختاري منطقة Europe قريبة، مثلاً Frankfurt).
2. Dashboard ← **Connect** ← انسخي الـ Connection string (شكله `postgresql://...neon.tech/neondb?sslmode=require`).
3. هاد سر: ما بينحط بالكود ولا بينرفع على GitHub.

الجداول بتنعمل لحالها أول ما السيرفر يشتغل (`database/schema_postgres.sql`).

## 2. Render
**الطريقة السهلة (Blueprint):** Render ← New ← **Blueprint** ← اختاري الريبو. بياخد الإعدادات من `render.yaml`
وبيسألك عن القيم السرية: `DATABASE_URL` و `GEMINI_API_KEY` و `DEMO_PASSWORD` (و `MICROSOFT_CLIENT_ID` و `MICROSOFT_CLIENT_SECRET` إذا بدك زر مايكروسوفت).

**أو يدوياً:** New ← Web Service ← الريبو، برانش `main`:
- Build Command: `pip install -r requirements.txt`
- Start Command: `python -m database.seed && python run.py`
- Instance Type: Free
- Environment: `HOST=0.0.0.0` و `HTTPS=1` و `SECRET_KEY` (نص عشوائي طويل) و `DATABASE_URL` و `GEMINI_API_KEY` و `DEMO_PASSWORD`

بعد النشر بيعطيكي رابط `https://<name>.onrender.com`.
إذا مفعّلة مايكروسوفت: سجلي `https://<name>.onrender.com/login/microsoft/callback` كـ Redirect URI على Entra.

## ملاحظات
- النسخة المجانية من Render بتنام بعد 15 دقيقة بدون زيارات، وأول فتحة بعدها بتاخد حوالي دقيقة. افتحيه قبل العرض بدقيقتين.
- لأنه البيانات على Neon، النوم وإعادة التشغيل ما بيمسحوا الحسابات (حتى حسابات مايكروسوفت) ولا الطلبات ولا الردود.
- `database.seed` بأمر التشغيل بيعمل `student1` و `student2` (بكلمة `DEMO_PASSWORD`) و `suhaila` لرئيسة القسم (بكلمة `CHAIR_PASSWORD`)، وإذا موجودين بيرجّع كلمات مرورهم لقيم الإعدادات. الحساب القديم `chair` بيتغير اسمه لـ `suhaila` لحاله.
- لتشغيل الاختبارات على Postgres: `TEST_DATABASE_URL=postgresql://... python -m pytest tests` (بيمسح الجداول، فاستعملي قاعدة تجريبية مش الحقيقية).
