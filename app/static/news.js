// الإشعارات: نسأل الخادم كل 20 ثانية. جديد؟ نحدّث الجرس، ونُظهر تنبيهاً، وإشعاراً من المتصفح إن سمح المستخدم.
(() => {
  const { user, news, sw, icon } = document.getElementById('news-js').dataset;
  const bell = document.getElementById('bell'), box = document.getElementById('toasts');
  const seen = `news-${user}`;
  const read = () => { try { return localStorage.getItem(seen) || ''; } catch { return ''; } };
  const save = (v) => { try { localStorage.setItem(seen, v); } catch { /* قد يتكرر التنبيه */ } };
  let known = read();
  const worker = 'serviceWorker' in navigator ? navigator.serviceWorker.register(sw).catch(() => null) : Promise.resolve(null);

  const toast = (d) => {
    const el = document.createElement('div');
    el.className = 'toast';
    const words = document.createElement('div'), title = document.createElement('b'), text = document.createElement('span');
    title.textContent = d.title;
    text.textContent = d.text;
    words.append(title, text);
    const open = document.createElement('a'), close = document.createElement('button');
    open.className = 'button';
    open.href = d.url;
    open.textContent = 'افتح';
    close.type = 'button';
    close.className = 'quiet';
    close.textContent = 'إغلاق';
    close.addEventListener('click', () => el.remove());
    el.append(words, open, close);
    box.replaceChildren(el);
    // يختفي وحده، إلا إذا كان المستخدم واقفاً عليه؛ والجرس يبقى يعدّ
    const leave = () => { if (el.matches(':hover, :focus-within')) setTimeout(leave, 3000); else el.remove(); };
    setTimeout(leave, 12000);
  };
  const system = async (d) => {
    if (!('Notification' in window) || Notification.permission !== 'granted' || !document.hidden) return;
    const reg = await worker;
    reg?.showNotification(d.title, { body: d.text, icon, badge: icon, tag: d.key, dir: 'rtl', lang: 'ar', data: { url: d.url } });
  };
  const check = async () => {
    try {
      const r = await fetch(news, { headers: { Accept: 'application/json' } });
      if (!r.ok || r.redirected) return;
      const d = await r.json(), count = bell.querySelector('.count');
      count.textContent = d.count;
      count.hidden = !d.count;
      if (d.key && d.key !== known) {
        known = d.key;
        save(known);
        toast(d);
        system(d);
      }
    } catch { /* لا اتصال: نحاول في المرة القادمة */ }
  };
  if (news) {
    check();
    setInterval(check, 20000);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });
  }

  // زر التفعيل في صفحة الإعدادات
  const ask = document.getElementById('allow-news');
  if (ask) {
    const state = document.getElementById('news-state');
    const show = () => {
      const p = 'Notification' in window ? Notification.permission : 'none';
      ask.hidden = p !== 'default';
      state.textContent = { granted: 'الإشعارات مفعّلة على هذا المتصفح، وتصلك ما دام الموقع مفتوحاً ولو في الخلفية.',
        denied: 'الإشعارات ممنوعة لهذا الموقع. فعّلها من إعدادات المتصفح نفسه.',
        default: 'فعّلها ليصلك إشعار وأنت في صفحة أخرى.', none: 'هذا المتصفح لا يدعم الإشعارات. على الآيفون أضف الموقع إلى الشاشة الرئيسية أولاً.' }[p];
    };
    ask.addEventListener('click', async () => { await Notification.requestPermission(); show(); });
    show();
  }
})();
