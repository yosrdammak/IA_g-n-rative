from app.agentic_rag import _deduplicate_chunks, _parse_json, _parse_pdf, list_documents


class FakeDocument:
    def __init__(self, page_content, metadata):
        self.page_content = page_content
        self.metadata = metadata


class FakePage:
    page_content = (
        "[IIT-001] Frais d'inscription\n"
        "Établissement : IIT | Catégorie : Admission | Niveau : Général | "
        "Source : https://iit.tn | Date de collecte : 2026-11-24\n"
        "Les frais d'inscription sont indiqués dans le règlement."
    )


class FakeLoader:
    def __init__(self, _path):
        pass

    def load(self):
        return [FakePage()]


def test_parse_pdf_extracts_sections_and_department_metadata():
    chunks, warnings = _parse_pdf(
        path=None,
        department="general",
        file_name="01_IIT_General_Admission_Reglement.pdf",
        loader=FakeLoader,
        document_type=FakeDocument,
    )

    assert warnings == []
    assert len(chunks) == 1
    assert chunks[0].metadata["id"] == "IIT-001"
    assert chunks[0].metadata["dept"] == "general"
    assert chunks[0].metadata["source"] == "https://iit.tn"
    assert "frais d'inscription" in chunks[0].page_content


def test_list_documents_includes_pdfs_in_subdirectories(tmp_path, monkeypatch):
    from app import agentic_rag

    pdf = (
        tmp_path
        / "filieres"
        / "general-admission-reglement"
        / "01_IIT_General_Admission_Reglement.pdf"
    )
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-")
    monkeypatch.setattr(agentic_rag, "DATA_DIR", tmp_path)

    documents = list_documents()

    assert len(documents) == 1
    assert documents[0]["file_name"] == pdf.name
    assert documents[0]["dept_key"] == "general"
    assert documents[0]["path"] == pdf


def test_deduplicate_chunks_prefers_filiere_document(tmp_path, monkeypatch):
    from app import agentic_rag

    monkeypatch.setattr(agentic_rag, "DATA_DIR", tmp_path)
    old_document = {
        "file_name": "05_old.pdf",
        "path": tmp_path / "05_old.pdf",
    }
    filiere_document = {
        "file_name": "05_new.pdf",
        "path": tmp_path / "filieres" / "tic" / "05_new.pdf",
    }
    old_chunk = FakeDocument(
        "Ancienne information",
        {"id": "IIT-024", "document": old_document["file_name"]},
    )
    filiere_chunk = FakeDocument(
        "Information actualisée",
        {"id": "IIT-024", "document": filiere_document["file_name"]},
    )

    chunks, warnings = _deduplicate_chunks(
        [(old_document, [old_chunk]), (filiere_document, [filiere_chunk])]
    )

    assert len(chunks) == 1
    assert chunks[0].page_content == "Information actualisée"
    assert "05_new.pdf" in warnings[0]


def test_parse_json_accepts_embedded_json_and_uses_fallback_for_invalid_output():
    assert _parse_json('résultat: {"dept": "tic"}', {}) == {"dept": "tic"}
    assert _parse_json("not json", {"intent": "kb"}) == {"intent": "kb"}
