// شاشة السؤال: إرسال، إظهار الجواب، ربط أرقام المصادر بحواشيها. بلا مكتبات.
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const form = $('#composer'), box = $('#question'), send = $('#send'), log = $('#log'), status = $('#status');
  const csrf = $('meta[name=csrf]').content;
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const idle = status.textContent;
  let busy = false;

  const post = async (url, body) => {
    const r = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF': csrf },
      body: JSON.stringify(body),
    });
    if (r.redirected) { location.href = r.url; throw new Error(''); }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || 'حدث خطأ. أعد المحاولة بعد قليل.');
    return data;
  };
  const say = (text, bad = false) => {
    status.textContent = text;
    status.classList.toggle('bad', bad);
  };
  const grow = () => {
    box.style.height = 'auto';
    box.style.height = `${Math.min(box.scrollHeight, 160)}px`;
  };
  const show = (el) => el.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' });

  const pending = (question) => {
    const el = document.createElement('article');
    el.className = 'entry is-waiting';
    const h = document.createElement('h2');
    h.className = 'q';
    h.textContent = question;
    const a = document.createElement('div');
    a.className = 'a';
    a.innerHTML = '<p class="laying"><i></i><i></i><i></i><span>أبحث في الوثائق الرسمية</span></p>';
    el.append(h, a);
    return el;
  };

  const ask = async (question) => {
    if (busy) return;
    busy = true;
    send.disabled = true;
    say('');
    const start = $('#start');
    if (start) start.hidden = true;
    const wait = pending(question);
    log.append(wait);
    show(wait);
    try {
      const { html } = await post('/api/ask', { question });
      const holder = document.createElement('template');
      holder.innerHTML = html.trim();
      const entry = holder.content.firstElementChild;
      entry.classList.add('arrived');
      wait.replaceWith(entry);
      show(entry);
      box.value = '';
      say(idle);
    } catch (e) {
      wait.remove();
      if (start && !log.children.length) start.hidden = false;
      box.value = question;
      say(e.message === 'Failed to fetch' ? 'لا يوجد اتصال. تأكد من الإنترنت ثم أعد المحاولة.' : e.message, true);
    } finally {
      busy = false;
      send.disabled = false;
      grow();
      if (matchMedia('(hover: hover)').matches) box.focus({ preventScroll: true });
    }
  };

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const q = box.value.trim();
    if (q) ask(q);
  });
  box.addEventListener('input', grow);
  box.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
  });

  const noteOf = (cite) => document.getElementById(cite.hash.slice(1));
  const light = (e, on) => {
    const cite = e.target.closest?.('.cite');
    if (cite) noteOf(cite)?.classList.toggle('lit', on);
  };
  for (const [type, on] of [['pointerover', true], ['pointerout', false], ['focusin', true], ['focusout', false]]) {
    log.addEventListener(type, (e) => light(e, on));
  }

  document.addEventListener('click', async (e) => {
    const sample = e.target.closest('[data-ask]');
    if (sample) return ask(sample.dataset.ask);

    const cite = e.target.closest('.cite');
    if (cite) {
      e.preventDefault();
      const note = noteOf(cite);
      note?.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'nearest' });
      note?.focus({ preventScroll: true });
      return;
    }

    const copy = e.target.closest('[data-copy]');
    if (copy) {
      const body = copy.closest('.a').cloneNode(true);
      body.querySelectorAll('.tools, .route, .cite').forEach((x) => x.remove());
      const links = [...copy.closest('.entry').querySelectorAll('.go')].map((a) => a.href);
      const text = [...body.querySelectorAll('p, li, dl > div')]
        .map((x) => (x.matches('div') ? `${$('dt', x).textContent}: ${$('dd', x).textContent}` : x.textContent).trim());
      const label = $('span', copy);
      try {
        await navigator.clipboard.writeText([...text, ...(links.length ? ['المصدر:', ...links] : [])].join('\n'));
        label.textContent = 'نُسخ مع المصدر';
      } catch { label.textContent = 'تعذّر النسخ'; }
      setTimeout(() => { label.textContent = 'انسخ الجواب'; }, 2200);
      return;
    }

    const forward = e.target.closest('[data-forward]');
    if (forward && !forward.disabled) {
      forward.disabled = true;
      const label = $('span', forward);
      try {
        const { text } = await post('/api/forward', { message: Number(forward.dataset.forward) });
        label.textContent = text;
      } catch (err) {
        label.textContent = err.message;
        forward.disabled = false;
      }
    }
  });

  // اقتراح التحويل: الطالب بيراجع رسالته وبيقرر يبعتها أو لا
  log.addEventListener('submit', async (e) => {
    const offer = e.target.closest('form[data-offer]');
    if (!offer) return;
    e.preventDefault();
    const button = $('button[type=submit]', offer);
    if (button.disabled) return;
    button.disabled = true;
    try {
      const r = await post('/api/forward', { message: Number(offer.dataset.offer), text: $('textarea', offer).value });
      const p = document.createElement('p');
      p.className = 'onward';
      p.textContent = r.text + ' ';
      const a = document.createElement('a');
      a.className = 'button';
      a.href = r.url;
      a.textContent = `تابع الطلب ${r.request_id}`;
      p.append(a);
      offer.replaceWith(p);
    } catch (err) {
      say(err.message, true);
      button.disabled = false;
    }
  });
  log.addEventListener('click', (e) => {
    const no = e.target.closest('[data-decline]');
    if (!no) return;
    const p = document.createElement('p');
    p.className = 'onward';
    p.textContent = 'تمام، ما بعثت إشي. إذا احتجت إشي تاني اسألني.';
    no.closest('form[data-offer]').replaceWith(p);
  });

  if (log.lastElementChild) log.lastElementChild.scrollIntoView({ block: 'start' });
})();
