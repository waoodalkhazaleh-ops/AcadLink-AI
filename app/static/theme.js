// نهار أو ليل، وحجم الخط: يُطبّقان قبل رسم الصفحة، ويُحفظ اختيار المستخدم في متصفحه.
(() => {
  const root = document.documentElement;
  const read = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
  const save = (k, v) => { try { localStorage.setItem(k, v); } catch { /* يبقى لهذه الصفحة فقط */ } };
  const apply = {
    theme: (v) => {
      root.dataset.theme = v;
      document.querySelector('meta[name=theme-color]').content = v === 'night' ? '#0A0F1E' : '#FFFFFF';
    },
    size: (v) => { root.dataset.size = v; },
  };
  apply.theme(read('theme') === 'night' ? 'night' : 'day');
  apply.size(['large', 'larger'].includes(read('size')) ? read('size') : 'normal');

  const mark = () => document.querySelectorAll('[data-pref]').forEach((el) => { el.checked = root.dataset[el.dataset.pref] === el.value; });
  document.addEventListener('DOMContentLoaded', mark);
  document.addEventListener('change', (e) => {
    const pref = e.target.dataset.pref;
    if (pref) { apply[pref](e.target.value); save(pref, e.target.value); }
  });
  // قائمة الحساب: تتسكّر لما تكبسي برّاها أو على Esc
  const closeMenus = (except) => document.querySelectorAll('details[data-menu][open]').forEach((d) => { if (d !== except) d.open = false; });
  document.addEventListener('click', (e) => closeMenus(e.target.closest('details[data-menu]')));
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeMenus(null); });

  document.addEventListener('click', (e) => {
    if (!e.target.closest('[data-mode]')) return;
    const theme = root.dataset.theme === 'night' ? 'day' : 'night';
    apply.theme(theme);
    save('theme', theme);
    mark();
  });
})();
