// أثناء تحديث البيانات: نتابع المرحلة، ونحدّث الصفحة عند الانتهاء.
(() => {
  const stage = document.getElementById('stage');
  if (!stage) return;
  const timer = setInterval(async () => {
    try {
      const d = await (await fetch(stage.dataset.status)).json();
      if (!d.running) { clearInterval(timer); location.reload(); return; }
      stage.textContent = d.stage;
    } catch { /* نحاول في المرة القادمة */ }
  }, 3000);
})();
