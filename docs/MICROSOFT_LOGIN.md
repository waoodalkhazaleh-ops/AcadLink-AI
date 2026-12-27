# الدخول بحساب مايكروسوفت الجامعي

الطالب بيكبس "ادخل بحساب مايكروسوفت الجامعي"، بيروح على صفحة مايكروسوفت الرسمية، وبعدها بيرجع على صفحة "اسأل" مباشرة.
الاتصال **مباشر مع Microsoft Entra ID** (بدون Firebase أو أي وسيط)، والدخول بكلمة المرور بيضل شغال زي ما هو.
إذا إعدادات مايكروسوفت فاضية، الزر ما بيظهر أصلاً.

## كيف بيشتغل (OpenID Connect + PKCE)

```text
/login/microsoft            ← نحوّل الطالب لـ login.microsoftonline.com (مع state و nonce عشوائيين بجلسته)
مايكروسوفت                  ← الطالب بيدخل بإيميل الجامعة وكلمة سره (إحنا ما بنشوفها أبداً)
/login/microsoft/callback   ← السيرفر بيبدّل الـ code بـ id_token، وبيتأكد من: توقيع مايكروسوفت، إنه لتطبيقنا،
                              إنه ما انتهى، الـ nonce، وإنه الإيميل @aabu.edu.jo  ← بيفتح جلسة عادية
```

| الملف | الدور |
|---|---|
| `app/microsoft_auth.py` | الإعدادات، والتحويل، والتحقق من التوكن، وشروط الحساب |
| `app/server.py` | المساران `/login/microsoft` و `/login/microsoft/callback` |
| `database/store.py` | `microsoft_user()`: أول دخول بينشئ الحساب (اسم المستخدم = الإيميل) |
| `app/templates/login.html` | الزر |
| `tests/test_microsoft_login.py` | الاختبارات (توقيع مزوّر، توكن منتهي، تطبيق ثاني، إيميل مش جامعي...) |

- الحساب الجديد طالب. الإيميلات المكتوبة بـ `CHAIR_EMAILS` بتدخل كرئيسة قسم.
- حسابات مايكروسوفت ما إلها كلمة مرور عندنا (بنخزن وحدة عشوائية ما حدا بيعرفها).
- ما بنخزن أي توكن من مايكروسوفت. بنحفظ الإيميل والاسم بس، بجدول `users` (يعني على Neon إذا موصولة).

## الإعداد (مرة وحدة): App registration على Microsoft Entra

1. ادخلي <https://entra.microsoft.com> (أو portal.azure.com) بأي حساب مايكروسوفت ← **App registrations** ← **New registration**.
2. **Name:** AcadLink
3. **Supported account types:**
   - **Accounts in any organizational directory (Multitenant)**، وخلي `MICROSOFT_TENANT=organizations`.
   - أو إذا قسم الحاسوب بالجامعة عمل التطبيق على حساب الجامعة: **Single tenant**، وحطي معرّف الـ tenant بـ `MICROSOFT_TENANT`.
4. **Redirect URI** ← نوع **Web** ← `https://<رابط الموقع على Render>/login/microsoft/callback`.
   لتجربة اللابتوب أضيفي كمان (من Authentication ← Add URI): `http://localhost:8000/login/microsoft/callback`
5. **Register**. من صفحة **Overview** انسخي **Application (client) ID**.
6. **Certificates & secrets** ← **New client secret** ← انسخي الـ **Value** فوراً (ما بيظهر مرة ثانية).

## الإعدادات

على Render (Environment) أو بملف `.env`:
```ini
MICROSOFT_CLIENT_ID=...
MICROSOFT_CLIENT_SECRET=...
MICROSOFT_TENANT=organizations
ALLOWED_EMAIL_DOMAINS=aabu.edu.jo
CHAIR_EMAILS=
```
على Render رابط الرجوع بينعرف لحاله. على اللابتوب افتحي **http://localhost:8000** (نفس الرابط المسجّل بالخطوة 4).
الـ Client secret سر: ما بينحط بالكود ولا بينرفع على GitHub.

## مشاكل معروفة
- **"حساب الجامعة بيحتاج موافقة مسؤول الأنظمة"** (AADSTS65001 أو "Need admin approval"): بعض الجامعات بتمنع الطلاب يوافقوا على تطبيقات خارجية. الحل إنه مسؤول الأنظمة بالجامعة يعطي **Admin consent** للتطبيق مرة وحدة، أو يسجل التطبيق على حساب الجامعة نفسها.
- **AADSTS50011**: رابط الرجوع مش نفسه المسجّل على Entra حرفياً (انتبهي لـ https والـ / بالآخر).
- **AADSTS7000215**: الـ Client secret غلط أو انتهى؛ اعملي واحد جديد.
- **"لازم تدخل بإيميل الجامعة"**: الحساب مش من `ALLOWED_EMAIL_DOMAINS`.
