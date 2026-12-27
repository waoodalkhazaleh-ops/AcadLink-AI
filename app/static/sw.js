// يعرض الإشعارات ويفتح الصفحة عند الضغط عليها. لا يحفظ أي صفحة، فلا تظهر نسخة قديمة من الموقع.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const url = new URL(e.notification.data?.url || '/', self.location.origin).href;
  e.waitUntil(self.clients.matchAll({ type: 'window' }).then(async (all) => {
    const tab = all[0];
    if (!tab) return self.clients.openWindow(url);
    await tab.focus();
    return tab.navigate(url);
  }));
});
