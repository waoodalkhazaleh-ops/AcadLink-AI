# الدخول بحساب مايكروسوفت (Firebase Authentication)

الطالب بيكبس "ادخل بحساب مايكروسوفت الجامعي"، بتفتح نافذة مايكروسوفت، وبعدها بيدخل على صفحة "اسأل" مباشرة.
الدخول بكلمة المرور بيضل شغال زي ما هو. إذا إعدادات Firebase فاضية، الزر ما بيظهر أصلاً.

## كيف بيشتغل

```text
المتصفح: نافذة مايكروسوفت (Firebase)  ←  ID token  ←  POST /login/microsoft
السيرفر: بيتأكد من توقيع التوكن بمفاتيح Google، وإنه لمشروعنا، وإنه من مايكروسوفت،
         وإنه الإيميل @aabu.edu.jo  ←  بيفتح جلسة عادية (نفس جلسة كلمة المرور)
```

| الملف | الدور |
|---|---|
| `app/microsoft_auth.py` | الإعدادات، والتحقق من التوكن، وشروط الحساب (النطاق، رئيسة القسم) |
| `app/server.py` | المسار `/login/microsoft`، وسياسة الأمان (CSP) اللي بتسمح لنافذة Firebase بس |
| `database/store.py` | `microsoft_user()`: أول دخول بينشئ الحساب (اسم المستخدم = الإيميل) |
| `app/templates/login.html` | الزر |
| `app/static/microsoft-login.js` | مكتبة Firebase مجمّعة محلياً (الموقع ما بيحمّل سكربتات من مواقع ثانية) |
| `tools/firebase-login/` | مصدر الملف السابق. لإعادة بنائه: `npm install && npm run build` |
| `tests/test_microsoft_login.py` | الاختبارات |

- الحساب الجديد طالب. الإيميلات المكتوبة بـ `CHAIR_EMAILS` بتدخل كرئيسة قسم.
- حسابات مايكروسوفت ما إلها كلمة مرور عندنا (بنخزن وحدة عشوائية ما حدا بيعرفها).
- ما بنخزن توكنات مايكروسوفت، وبنطلع من Firebase بالمتصفح فوراً بعد ما السيرفر يفتح الجلسة.

## الإعداد (مرة وحدة)

### 1. مشروع Firebase
1. <https://console.firebase.google.com> ← Add project.
2. Project settings ← General ← Your apps ← أضيفي تطبيق **Web**. انسخي `apiKey` و `authDomain` و `projectId`.
3. Authentication ← Get started ← Sign-in method ← **Microsoft** ← Enable.
   هون بيطلع **Callback URL** شكله `https://<project-id>.firebaseapp.com/__/auth/handler`. انسخيه.
4. Authentication ← Settings ← Authorized domains: `localhost` موجود تلقائياً. أضيفي دومين الاستضافة لما يصير في.

### 2. تطبيق على Microsoft Entra (Azure)
1. <https://entra.microsoft.com> (أو portal.azure.com) ← App registrations ← New registration.
2. Supported account types:
   - إذا عندك صلاحية على حساب الجامعة: **Accounts in this organizational directory only**، وحطي معرّف الـ tenant بـ `MICROSOFT_TENANT`.
   - غير هيك: **Accounts in any organizational directory and personal Microsoft accounts**، وخلي `MICROSOFT_TENANT=common`.
     السيرفر برضه ما بيقبل إلا إيميلات `@aabu.edu.jo`.
3. Redirect URI ← Web ← الصقي الـ Callback URL من Firebase.
4. انسخي **Application (client) ID**. من Certificates & secrets ← New client secret انسخي الـ **Value**.
5. ارجعي لـ Firebase ← Microsoft ← حطي الـ Client ID والـ Client secret ← Save.

### 3. ملف `.env`
```ini
FIREBASE_API_KEY=...
FIREBASE_AUTH_DOMAIN=<project-id>.firebaseapp.com
FIREBASE_PROJECT_ID=<project-id>
MICROSOFT_TENANT=common
ALLOWED_EMAIL_DOMAINS=aabu.edu.jo
CHAIR_EMAILS=suhila@aabu.edu.jo
```
بعدها `pip install -r requirements.txt` و `python run.py`، وافتحي **http://localhost:8000** (مش 127.0.0.1، لأنه Firebase بيقبل الدومينات المسجلة بس).

`.env` ما بينرفع على GitHub. الـ Client secret تاع مايكروسوفت بيضل جوا Firebase بس، وما بيلزم بالمشروع أبداً.

## مشاكل معروفة
- **"المتصفح منع نافذة الدخول"**: اسمحي بالنوافذ المنبثقة للموقع.
- **auth/unauthorized-domain**: الدومين مش بقائمة Authorized domains.
- **AADSTS50011** (من مايكروسوفت): الـ Redirect URI بـ Azure مش نفس الـ Callback URL تاع Firebase.
- **"لازم تدخل بإيميل الجامعة"**: الحساب مش من `ALLOWED_EMAIL_DOMAINS`.
