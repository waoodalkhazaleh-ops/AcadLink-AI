"""أدوات مشتركة بين الـ scrapers: السياق (Context)، جداول HTML، التواريخ العربية، المرفقات."""
from __future__ import annotations

import hashlib
import logging
import mimetypes
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from ..metadata import make_record
from ..text import clean_text, slugify_en

log = logging.getLogger(__name__)

# ---------------------------------------------------------------- context


@dataclass
class Context:
    cfg: dict
    session: object            # PoliteSession
    store: object              # TermStore
    term: object               # Term
    base_dir: Path             # مجلد scraper/
    departments: list[dict] = field(default_factory=list)
    failures: list[dict] = field(default_factory=list)
    documents: list[dict] = field(default_factory=list)
    page_cache: dict = field(default_factory=dict)

    @property
    def authority(self) -> str:
        return self.cfg["project"]["source_authority"]

    def fail(self, dataset: str, url: str | None, reason: str) -> None:
        log.warning("[%s] فشل: %s — %s", dataset, url, reason)
        self.failures.append({"dataset": dataset, "url": url, "reason": reason})

    def get_html(self, dataset: str, url: str, raw_name: str | None = None) -> str:
        """GET مع cache داخل التشغيل + حفظ snapshot في raw/."""
        if url not in self.page_cache:
            r = self.session.get(url)
            self.page_cache[url] = r.text
            self.store.save_raw(dataset, url, r.text, raw_name)
        return self.page_cache[url]

    def record(self, dataset: str, **kw) -> dict:
        return make_record(dataset=dataset, term=self.term, source_authority=self.authority,
                           category=self.cfg["sources"].get(dataset, {}).get("category", dataset), **kw)

    def abs_url(self, href: str, site: str = "main") -> str:
        return urljoin(self.cfg["sites"][site] + "/", href)


# ---------------------------------------------------------------- HTML helpers


def soup_of(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def parse_table(table: Tag) -> list[dict]:
    """جدول HTML عام → قائمة dicts. العناوين من thead/th أو أول صف."""
    rows = table.find_all("tr")
    if not rows:
        return []
    head_cells = None
    thead = table.find("thead")
    if thead:
        head_cells = [clean_text(c.get_text(" ")) for c in thead.find_all(["th", "td"])]
        body_rows = [r for r in rows if r.find_parent("thead") is None]
    elif rows[0].find("th") and not rows[0].find("td"):
        head_cells = [clean_text(c.get_text(" ")) for c in rows[0].find_all(["th", "td"])]
        body_rows = rows[1:]
    else:
        body_rows = rows
    out = []
    for r in body_rows:
        cells = [clean_text(c.get_text(" ")) for c in r.find_all(["td", "th"])]
        if not any(cells):
            continue
        if head_cells and len(head_cells) == len(cells):
            out.append({(h or f"col_{i}"): v for i, (h, v) in enumerate(zip(head_cells, cells))})
        else:
            out.append({f"col_{i}": v for i, v in enumerate(cells)})
    return out


_JUNK_CLASS = re.compile(r"(footer|header|navbar|nav-|menu|breadcrumb|subscribe|pages-title|cookie|accessibility|social)", re.I)


def main_content(soup: BeautifulSoup) -> Tag:
    """أفضل تقدير لمحتوى الصفحة الأساسي بدون القوائم والتذييل."""
    soup = BeautifulSoup(str(soup), "lxml")  # نسخة حتى ما نخرّب الأصل
    for t in soup(["script", "style", "noscript", "svg", "header", "footer", "nav", "form"]):
        t.decompose()
    for t in soup.find_all(class_=_JUNK_CLASS):
        t.decompose()
    return soup.find("main") or soup.body or soup


ATTACH_EXT = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx")


def find_attachments(container: Tag, base_url: str) -> list[str]:
    urls = []
    for a in container.find_all("a", href=True):
        href = a["href"].strip()
        path = unquote(urlparse(href).path).lower()
        if path.endswith(ATTACH_EXT) or ("prodstorage" in href and "/image/" not in href):
            u = urljoin(base_url, href)
            if u not in urls:
                urls.append(u)
    return urls


def download_attachments(ctx: Context, dataset: str, urls: list[str], name_prefix: str,
                         title: str, page_url: str) -> list[dict]:
    """ينزّل المرفقات إلى documents/ بأسماء إنجليزية واضحة، ويسجّل metadata لكل ملف."""
    saved = []
    for i, u in enumerate(urls, 1):
        try:
            r = ctx.session.get(u, expect_html=False)
        except Exception as e:  # noqa: BLE001
            ctx.fail(dataset, u, f"تعذّر تنزيل المرفق: {e}")
            continue
        ext = Path(urlparse(u).path).suffix.lower()
        if ext not in ATTACH_EXT:
            ext = mimetypes.guess_extension((r.content_type or "").split(";")[0].strip()) or ".bin"
        fname = f"{slugify_en(name_prefix, 60)}_{i}{ext}" if len(urls) > 1 else f"{slugify_en(name_prefix, 60)}{ext}"
        ctx.store.save_document(r.content, fname)
        sha = hashlib.sha256(r.content).hexdigest()
        original = unquote(Path(urlparse(u).path).name)
        rec = ctx.record(dataset, record_key=f"doc-{fname}", title=title, source_url=u, file_name=fname,
                         data={"record_type": "document", "original_file_name": original,
                               "page_url": page_url, "sha256": sha, "file_size_bytes": len(r.content)},
                         language=None)
        rec["document_id"] = "SCR-DOC-" + slugify_en(fname, 70).upper()
        ctx.documents.append(rec)
        saved.append({"url": u, "file_name": fname, "sha256": sha})
    return saved


# ---------------------------------------------------------------- dates

_MONTHS = {
    "كانون الثاني": 1, "شباط": 2, "آذار": 3, "اذار": 3, "نيسان": 4, "أيار": 5, "ايار": 5,
    "حزيران": 6, "تموز": 7, "آب": 8, "اب": 8, "أيلول": 9, "ايلول": 9, "تشرين الأول": 10,
    "تشرين الاول": 10, "تشرين الثاني": 11, "كانون الأول": 12, "كانون الاول": 12,
    "يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4, "مايو": 5, "يونيو": 6,
    "يوليو": 7, "أغسطس": 8, "اغسطس": 8, "سبتمبر": 9, "أكتوبر": 10, "اكتوبر": 10,
    "نوفمبر": 11, "ديسمبر": 12,
}
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def parse_ar_date(text: str | None) -> str | None:
    """'14 كانون الأول 2026' أو '25-09-2024' أو '2026/12/14' → '2026-12-14'. غير ذلك → None."""
    if not text:
        return None
    t = clean_text(text).translate(_AR_DIGITS)
    m = re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", t)
    if m:
        d, mo, y = map(int, m.groups())
        return f"{y:04d}-{mo:02d}-{d:02d}" if 1 <= mo <= 12 and 1 <= d <= 31 else None
    m = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", t)
    if m:
        y, mo, d = map(int, m.groups())
        return f"{y:04d}-{mo:02d}-{d:02d}" if 1 <= mo <= 12 and 1 <= d <= 31 else None
    for name in sorted(_MONTHS, key=len, reverse=True):
        m = re.search(rf"(\d{{1,2}})\s+{name}\s+(\d{{4}})", t)
        if m:
            return f"{int(m.group(2)):04d}-{_MONTHS[name]:02d}-{int(m.group(1)):02d}"
    return None


def page_slug(url: str) -> str:
    return unquote(urlparse(url).path.rstrip("/").split("/")[-1])
