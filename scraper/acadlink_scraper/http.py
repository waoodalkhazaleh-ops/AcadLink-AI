"""طبقة الاتصال بالإنترنت — Scraping "مهذب" (polite).

- User-Agent واضح يعرّف بالمشروع.
- تأخير ثابت بين الطلبات (حتى ما نضغط على سيرفر الجامعة).
- إعادة المحاولة (retries) مع timeout.
- احترام robots.txt.
- كشف صفحة تحدّي F5/TSPD (حماية ضد البوتات في web2) والتوقف عندها بخطأ واضح: لا نتجاوزها.
- Playwright يُستخدم فقط لصفحة تُبنى بـ JavaScript (مثل التقويم الجديد)، وليس لتجاوز حماية.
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
        self.user_agent = h["user_agent"]
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": self.user_agent,
            "Accept-Language": "ar,en;q=0.8",
        })
        self._last = 0.0
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._browser = None
        self.stats = {"requests": 0, "failures": 0}

    # ---------- robots.txt ----------
    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            self._robots[base] = self._load_robots(base)
        rp = self._robots[base]
        return False if rp is None else rp.can_fetch(self.user_agent, url)

    def _load_robots(self, base: str) -> urllib.robotparser.RobotFileParser | None:
        """يرجّع القواعد، أو None إذا تعذّرت قراءة الملف (وقتها ما بنجمع من هذا الموقع).

        4xx = الموقع ما نشر robots.txt، يعني لا يوجد منع. أما عطل السيرفر أو الشبكة
        فمعناه إننا ما بنعرف المسموح، فنتوقف بدل ما نفترض (RFC 9309).
        """
        rp = urllib.robotparser.RobotFileParser()
        for attempt in range(1, self.max_retries + 1):
            self._wait()
            try:
                r = self.s.get(urljoin(base, "/robots.txt"), timeout=self.timeout)
                if r.status_code < 500:
                    rp.parse(r.text.splitlines() if r.status_code == 200 else [])
                    return rp
                log.warning("robots.txt رجّع HTTP %s من %s", r.status_code, base)
            except requests.RequestException as e:
                log.warning("تعذّرت قراءة robots.txt من %s: %s", base, e)
            time.sleep(self.backoff * attempt)
        return None

    def _wait(self):
        gap = time.monotonic() - self._last
        if gap < self.delay:
            time.sleep(self.delay - gap)
        self._last = time.monotonic()

    # ---------- الطلب الأساسي ----------
    def fetch(self, url: str, method: str = "GET", data: dict | None = None,
              expect_html: bool = True) -> Response:
        if not self.allowed(url):
            raise RobotsDisallowed(f"robots.txt يمنع الرابط أو تعذّرت قراءته: {url}")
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

        self.stats["failures"] += 1
        if isinstance(last_err, BotChallengeError):
            # قاعدة الفريق: لا نتجاوز الحماية. المصدر يُنزَّل يدوياً ويُسجَّل رابطه.
            raise BotChallengeError(f"{last_err} — نزّليه يدوياً وسجّلي رابطه")
        raise last_err if isinstance(last_err, FetchError) else FetchError(str(last_err))

    def get(self, url: str, **kw) -> Response:
        return self.fetch(url, "GET", **kw)

    def post(self, url: str, data: dict, **kw) -> Response:
        return self.fetch(url, "POST", data=data, **kw)

    def render(self, url: str, wait_ms: int = 4000) -> Response:
        """صفحة تُبنى بـ JavaScript فقط (مثل التقويم الجديد) → Playwright مباشرة."""
        if not self.allowed(url):
            raise RobotsDisallowed(f"robots.txt يمنع الرابط أو تعذّرت قراءته: {url}")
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

    لصفحة محتواها يُبنى بـ JavaScript فقط: يفتحها كأي زائر، ينتظر، ثم يرجّع الـ HTML.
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
