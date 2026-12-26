// تسجيل الدخول بحساب مايكروسوفت عن طريق Firebase Authentication.
// الإعدادات تيجي من خصائص الزر (data-*) لأنه سياسة الأمان بالموقع بتمنع السكربت داخل الصفحة.
// الخطوات: نافذة مايكروسوفت ← Firebase بيعطينا ID token ← بنبعته للسيرفر (/login/microsoft)
// والسيرفر بيتأكد منه بنفسه قبل ما يفتح الجلسة.
import { initializeApp } from 'firebase/app';
import { getAuth, OAuthProvider, signInWithPopup, signOut, browserSessionPersistence, setPersistence } from 'firebase/auth';

const button = document.getElementById('microsoft-login');
const problem = document.getElementById('microsoft-error');

function show(text) {
  problem.textContent = text;
  problem.hidden = false;
}

if (button) {
  const d = button.dataset;
  const app = initializeApp({ apiKey: d.apiKey, authDomain: d.authDomain, projectId: d.projectId });
  const auth = getAuth(app);
  const provider = new OAuthProvider('microsoft.com');
  provider.setCustomParameters({ prompt: 'select_account', tenant: d.tenant || 'common' });

  button.addEventListener('click', async () => {
    button.disabled = true;
    problem.hidden = true;
    try {
      await setPersistence(auth, browserSessionPersistence);
      const result = await signInWithPopup(auth, provider);
      const idToken = await result.user.getIdToken();
      const r = await fetch(d.endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF': d.csrf },
        body: JSON.stringify({ id_token: idToken }),
      });
      const out = await r.json().catch(() => ({}));
      await signOut(auth);              // الجلسة عند سيرفرنا، مش عند Firebase
      if (r.ok && out.next) {
        window.location.assign(out.next);
        return;
      }
      show(out.error || 'ما قدرنا ندخلك. جرّب مرة ثانية.');
    } catch (e) {
      const cancelled = e && (e.code === 'auth/popup-closed-by-user' || e.code === 'auth/cancelled-popup-request');
      if (!cancelled) {
        show(e && e.code === 'auth/popup-blocked'
          ? 'المتصفح منع نافذة الدخول. اسمح بالنوافذ المنبثقة لهذا الموقع وجرّب مرة ثانية.'
          : 'ما قدرنا نكمل الدخول بمايكروسوفت. جرّب مرة ثانية.');
      }
    } finally {
      button.disabled = false;
    }
  });
}
