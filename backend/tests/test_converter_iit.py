import re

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


def test_raw_text_ids_continue_after_existing_ids_and_isb_detection_is_specific():
    parsed = converter_iit._reformulate_raw_text(
        "Admission\nConditions d'accès au programme.",
        existing_ids={"IIT-001", "IIT-003"},
    )
    assert parsed.sections[0].id == "IIT-004"

    iit_doc = converter_iit._reformulate_raw_text(
        "Génie industriel\nProgramme de finance et management MBA.\nDétails du cursus."
    )
    isb_doc = converter_iit._reformulate_raw_text(
        "ISB — International School of Business\nAdmission\nPrésentation."
    )
    assert iit_doc.sections[0].id.startswith("IIT-")
    assert isb_doc.sections[0].id.startswith("ISB-")


def test_converter_uses_existing_pdf_ids_for_a_new_raw_upload(tmp_path, monkeypatch):
    source = tmp_path / "source.txt"
    source.write_text("Admission\nConditions d'accès au programme.\n", encoding="utf-8")
    monkeypatch.setattr(
        converter_iit, "_register_fonts", lambda fonts_dir=None: ("Helvetica", "Helvetica-Bold")
    )

    first_pdf = tmp_path / "first.pdf"
    second_pdf = tmp_path / "second.pdf"
    converter_iit.docx_or_pdf_to_iit_pdf(source, first_pdf)
    converter_iit.docx_or_pdf_to_iit_pdf(source, second_pdf)

    def section_ids(path):
        with pdfplumber.open(path) as pdf:
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        return re.findall(r"\[(IIT-\d{3,})\]", text)

    first_ids = section_ids(first_pdf)
    second_ids = section_ids(second_pdf)
    assert first_ids
    assert second_ids
    assert set(first_ids).isdisjoint(second_ids)
