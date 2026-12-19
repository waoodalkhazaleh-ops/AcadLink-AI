"""طبقة الاتصال بالإنترنت — Scraping "مهذب" (polite).

- User-Agent واضح يعرّف بالمشروع.
- تأخير ثابت بين الطلبات (حتى ما نضغط على سيرفر الجامعة).
- إعادة المحاولة (retries) مع timeout.
- احترام robots.txt.
- كشف صفحة تحدّي F5/TSPD (حماية ضد البوتات في web2) ورفع خطأ واضح.
- خيار احتياطي: Playwright (متصفح حقيقي) إذا كانت الصفحة تحتاج JavaScript.
  لا يوجد هنا أي تسجيل دخول ولا تجاوز لكلمات سر أو CAPTCHA.
"""
from __future__ import annotations

import logging
import time
import urllib.robotparser
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import requests

log = logging.getLogger(__name__)


class FetchError(Exception):
    """فشل جلب صفحة بعد كل المحاولات."""


class BotChallengeError(FetchError):
    """السيرفر رجّع صفحة تحدّي JavaScript (F5 TSPD) بدل المحتوى."""


class RobotsDisallowed(FetchError):
    """robots.txt يمنع هذا الرابط — ما بنجمعه."""


@dataclass
class Response:
    url: str
    status: int
    text: str
    content: bytes
    content_type: str
    via: str = "requests"   # requests أو playwright


def looks_like_bot_challenge(text: str) -> bool:
    """صفحة F5 TSPD: فيها /TSPD/ ومحتواها الحقيقي قليل جداً."""
    if "/TSPD/" not in text:
        return False
    # صفحات web2 الحقيقية فيها أيضاً سكربت TSPD، فنفحص حجم المحتوى الفعلي
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(text, "lxml")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    visible = soup.get_text(" ", strip=True)
    has_data = bool(soup.find(["table", "select", "form", "h1", "article"]))
    return len(visible) < 200 and not has_data


class PoliteSession:
    def __init__(self, cfg: dict):
        h = cfg["http"]
        self.delay = float(h.get("delay_seconds", 2))
        self.timeout = float(h.get("timeout_seconds", 30))
        self.max_retries = int(h.get("max_retries", 3))
        self.backoff = float(h.get("backoff_seconds", 3))
        self.respect_robots = bool(h.get("respect_robots_txt", True))
        self.allow_browser = bool(h.get("allow_playwright_fallback", False))
        self.user_agent = h["user_agent"]
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": self.user_agent,
            "Accept-Language": "ar,en;q=0.8",
        })
        self._last = 0.0
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._browser = None
        self.stats = {"requests": 0, "failures": 0, "browser_fallbacks": 0}

    # ---------- robots.txt ----------
    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.s.get(urljoin(base, "/robots.txt"), timeout=self.timeout)
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except requests.RequestException:
                rp = None  # robots غير متاح → نكمّل بحذر
            self._robots[base] = rp
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    def _wait(self):
        gap = time.monotonic() - self._last
        if gap < self.delay:
            time.sleep(self.delay - gap)
        self._last = time.monotonic()

    # ---------- الطلب الأساسي ----------
    def fetch(self, url: str, method: str = "GET", data: dict | None = None,
              expect_html: bool = True) -> Response:
        if not self.allowed(url):
            raise RobotsDisallowed(f"robots.txt يمنع: {url}")
        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._wait()
            self.stats["requests"] += 1
            try:
                r = self.s.request(method, url, data=data, timeout=self.timeout)
                ctype = r.headers.get("content-type", "")
                if r.status_code == 404:
                    raise FetchError(f"404 الصفحة غير موجودة: {url}")
                if r.status_code >= 500 or r.status_code == 429:
                    raise FetchError(f"HTTP {r.status_code}")
                if r.status_code >= 400:
                    raise FetchError(f"HTTP {r.status_code}: {url}")
                text = ""
                if expect_html or "text" in ctype or "xml" in ctype or "json" in ctype:
                    r.encoding = r.encoding if (r.encoding and r.encoding.lower() != "iso-8859-1") else "utf-8"
                    text = r.text
                    if looks_like_bot_challenge(text):
                        raise BotChallengeError(f"صفحة تحقق F5/TSPD بدل المحتوى: {url}")
                return Response(r.url, r.status_code, text, r.content, ctype)
            except BotChallengeError as e:
                last_err = e
                break  # إعادة المحاولة بنفس الطريقة ما بتفيد
            except FetchError as e:
                last_err = e
                if "404" in str(e):
                    break
            except requests.RequestException as e:
                last_err = e
            log.warning("محاولة %d/%d فشلت لـ %s: %s", attempt, self.max_retries, url, last_err)
            time.sleep(self.backoff * attempt)

        if isinstance(last_err, BotChallengeError) and self.allow_browser:
            log.info("نجرب المتصفح (Playwright) لـ %s", url)
            self.stats["browser_fallbacks"] += 1
            return self.browser().fetch(url, method=method, data=data)
        self.stats["failures"] += 1
        raise last_err if isinstance(last_err, FetchError) else FetchError(str(last_err))

    def get(self, url: str, **kw) -> Response:
        return self.fetch(url, "GET", **kw)

    def post(self, url: str, data: dict, **kw) -> Response:
        return self.fetch(url, "POST", data=data, **kw)

    def render(self, url: str, wait_ms: int = 4000) -> Response:
        """صفحة تُبنى بـ JavaScript فقط (مثل التقويم الجديد) → Playwright مباشرة."""
        if not self.allowed(url):
            raise RobotsDisallowed(f"robots.txt يمنع: {url}")
        self._wait()
        return self.browser().render(url, wait_ms=wait_ms)

    def browser(self) -> "BrowserFetcher":
        if self._browser is None:
            self._browser = BrowserFetcher(self.user_agent, self.timeout)
        return self._browser

    def close(self):
        if self._browser:
            self._browser.close()
        self.s.close()


class BrowserFetcher:
    """متصفح Chromium بدون واجهة (headless) عبر Playwright.

    يفتح الصفحة كأي زائر، ينتظر تحميلها، ثم يرجّع الـ HTML.
    لطلبات POST (جريدة المواد): يفتح صفحة الأصل ثم ينفّذ fetch من داخلها
    — نفس ما يعمله زر "بحث" في الموقع.
    """

    def __init__(self, user_agent: str, timeout: float):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:  # pragma: no cover
            raise FetchError(
                "Playwright غير مثبّت. نفّذي: pip install playwright && python -m playwright install chromium"
            ) from e
        self._pw = sync_playwright().start()
        self._b = self._pw.chromium.launch(headless=True)
        self._ctx = self._b.new_context(user_agent=user_agent, locale="ar-JO")
        self._page = self._ctx.new_page()
        self._timeout = int(timeout * 1000)

    def _origin_page(self, url: str):
        p = urlparse(url)
        origin = f"{p.scheme}://{p.netloc}"
        if not self._page.url.startswith(origin):
            self._page.goto(url if p.path.endswith(".jsp") else origin, timeout=self._timeout,
                            wait_until="networkidle")

    def fetch(self, url: str, method: str = "GET", data: dict | None = None) -> Response:
        try:
            if method == "GET":
                resp = self._page.goto(url, timeout=self._timeout, wait_until="networkidle")
                html = self._page.content()
                return Response(self._page.url, resp.status if resp else 200, html,
                                html.encode("utf-8"), "text/html", via="playwright")
            # POST: افتح صفحة من نفس الموقع ثم fetch من داخلها
            parent = url.rsplit("/", 1)[0] + "/"
            self._origin_page(parent + "mat_program_main.jsp" if "MatProgram" in url else parent)
            result = self._page.evaluate(
                """async ([u, d]) => {
                    const r = await fetch(u, {method: 'POST',
                        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                        body: new URLSearchParams(d)});
                    return {status: r.status, text: await r.text()};
                }""",
                [url, data or {}],
            )
            if looks_like_bot_challenge(result["text"]):
                raise BotChallengeError(f"حتى المتصفح استلم صفحة تحقق: {url}")
            return Response(url, result["status"], result["text"], result["text"].encode("utf-8"),
                            "text/html", via="playwright")
        except BotChallengeError:
            raise
        except Exception as e:  # noqa: BLE001
            raise FetchError(f"Playwright فشل في {url}: {e}") from e

    def render(self, url: str, wait_ms: int = 4000) -> Response:
        try:
            resp = self._page.goto(url, timeout=self._timeout, wait_until="networkidle")
            self._page.wait_for_timeout(wait_ms)
            html = self._page.content()
            return Response(self._page.url, resp.status if resp else 200, html,
                            html.encode("utf-8"), "text/html", via="playwright")
        except Exception as e:  # noqa: BLE001
            raise FetchError(f"Playwright فشل في عرض {url}: {e}") from e

    def close(self):
        try:
            self._ctx.close()
            self._b.close()
            self._pw.stop()
        except Exception:  # noqa: BLE001
            pass
