from app.converter_iit import _default_document_title
from app import converter_iit
import pdfplumber


def test_default_document_title_formats_department_and_acronym():
    assert (
        _default_document_title("03_IIT_Architecture_ISA.pdf")
        == "IIT — Architecture (ISA)"
    )


def test_default_document_title_ignores_generated_upload_suffix():
    assert (
        _default_document_title("03_IIT_Architecture_ISA-f4dcac6f34e3.pdf")
        == "IIT — Architecture (ISA)"
    )


def test_cover_title_starts_near_top_of_page(tmp_path, monkeypatch):
    source = tmp_path / "source.txt"
    source.write_text("Admission\nConditions d'inscription\n", encoding="utf-8")
    output = tmp_path / "standardized.pdf"
    title = "IIT — Informations générales, admission, frais, règlement intérieur, vie étudiante"

    monkeypatch.setattr(
        converter_iit, "_register_fonts", lambda fonts_dir=None: ("Helvetica", "Helvetica-Bold")
    )
    converter_iit.docx_or_pdf_to_iit_pdf(source, output, doc_title=title)

    with pdfplumber.open(output) as pdf:
        page = pdf.pages[0]
        text = " ".join((page.extract_text() or "").split())
        first_word = page.extract_words()[0]

    assert title in text
    assert "IIT (Institut International de Technologie), Sfax, Tunisie" in text
    assert first_word["text"] == "IIT"
    assert first_word["top"] < 75
