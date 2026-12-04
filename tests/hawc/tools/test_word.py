from docx import Document

from hawc.tools.word import add_url_hyperlink, write_setting_p


def test_write_setting_p():
    doc = Document()
    write_setting_p(doc, "Title: ", "value")
    runs = doc.paragraphs[0].runs
    assert [(r.text, r.bold) for r in runs] == [("Title: ", True), ("value", None)]


def test_add_url_hyperlink():
    doc = Document()
    paragraph = doc.add_paragraph()
    add_url_hyperlink(paragraph, "https://example.com", "link")
    assert list(doc.part.rels.values())[-1].target_ref == "https://example.com"
    assert paragraph.runs[0].font.underline is True
    assert "link" in paragraph._p.xml
