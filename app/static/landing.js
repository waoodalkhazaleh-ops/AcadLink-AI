// صفحة البداية: تبديل الأمثلة. تتوقف الحركة عند أول ضغطة، أو مع "تقليل الحركة".
(() => {
  const demo = document.getElementById('demo');
  const tabs = [...demo.querySelectorAll('[data-demo]')], items = [...demo.querySelectorAll('.demo-item')];
  let now = 0;
  const show = (i) => {
    now = i;
    items.forEach((el, n) => { el.hidden = n !== i; });
    tabs.forEach((el, n) => el.setAttribute('aria-pressed', n === i));
  };
  let timer = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0
    : setInterval(() => { if (!demo.matches(':hover, :focus-within')) show((now + 1) % items.length); }, 5500);
  demo.addEventListener('click', (e) => {
    const tab = e.target.closest('[data-demo]');
    if (tab) { clearInterval(timer); show(Number(tab.dataset.demo)); }
  });
})();
