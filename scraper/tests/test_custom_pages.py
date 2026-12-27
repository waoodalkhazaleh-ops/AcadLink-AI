"""صفحات SharePoint الثابتة: المحتوى مش بأول منطقة بالصفحة (أول منطقة هي القائمة الجانبية)."""
from acadlink_scraper.scrapers.legacy.custom_pages import parse_content_text

PAGE = """<html><body><div id="DeltaPlaceHolderMain">
  <div class="col-md-3"><div class="ms-webpart-zone">
    <div class="ms-rtestate-field"><p>التعليمات</p><p>تخصصات البكالوريس</p></div></div></div>
  <div class="col-md-9"><div class="ms-webpart-zone">
    <div class="ms-rtestate-field">
      <p>السؤال الرابع: كيف يمكن للطالب تأجيل دراسته وما المدة القصوى للتأجيل المسموح بها؟</p>
      <p>الجواب : أن يتقدم بطلب لتأجيل دراسته على النموذج المقرر قبل نهاية الأسبوع الثاني من بدء الفصل.</p>
    </div></div></div>
</div></body></html>"""


def test_reads_content_zone_not_side_menu():
    text = parse_content_text(PAGE)
    assert "كيف يمكن للطالب تأجيل دراسته" in text
    assert "قبل نهاية الأسبوع الثاني" in text
    assert "تخصصات البكالوريس" not in text


def test_page_without_rich_text_falls_back():
    assert parse_content_text("<html><body><div id='DeltaPlaceHolderMain'><p>نص بسيط</p></div></body></html>")
