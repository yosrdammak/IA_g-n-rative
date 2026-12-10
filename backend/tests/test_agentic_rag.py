from threading import Lock

import pytest

from app.agentic_rag import (
    AgenticRAG,
    KnowledgeBase,
    _deduplicate_chunks,
    _parse_json,
    _parse_pdf,
    department_for_document,
    list_documents,
)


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
    assert "IIT" in chunks[0].page_content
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
    unknown_prefix_pdf = (
        tmp_path
        / "filieres"
        / "marketing"
        / "12_ISB_Marketing.pdf"
    )
    unknown_prefix_pdf.parent.mkdir(parents=True)
    unknown_prefix_pdf.write_bytes(b"%PDF-")
    long_prefix_pdf = tmp_path / "filieres" / "genie-civil" / "123_IIT_Genie_Civil.pdf"
    long_prefix_pdf.parent.mkdir(parents=True)
    long_prefix_pdf.write_bytes(b"%PDF-")
    monkeypatch.setattr(agentic_rag, "DATA_DIR", tmp_path)

    documents = list_documents()
    documents_by_name = {document["file_name"]: document for document in documents}

    assert len(documents) == 3
    assert documents_by_name[pdf.name]["dept_key"] == "general"
    assert documents_by_name[pdf.name]["path"] == pdf
    assert documents_by_name[unknown_prefix_pdf.name]["id"] == 12
    assert documents_by_name[unknown_prefix_pdf.name]["dept_key"] == "general"
    assert documents_by_name[long_prefix_pdf.name]["id"] == 123
    assert documents_by_name[long_prefix_pdf.name]["dept_key"] == "civil"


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


def test_deduplicate_chunks_prefers_newest_document(tmp_path, monkeypatch):
    from app import agentic_rag

    monkeypatch.setattr(agentic_rag, "DATA_DIR", tmp_path)
    old_document = {
        "file_name": "05_old.pdf",
        "path": tmp_path / "filieres" / "tic" / "05_old.pdf",
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    new_document = {
        "file_name": "05_new.pdf",
        "path": tmp_path / "05_new.pdf",
        "updated_at": "2026-02-01T00:00:00+00:00",
    }
    old_chunk = FakeDocument("Ancienne information", {"id": "IIT-024", "document": "05_old.pdf"})
    new_chunk = FakeDocument("Information récente", {"id": "IIT-024", "document": "05_new.pdf"})

    chunks, _warnings = _deduplicate_chunks(
        [(old_document, [old_chunk]), (new_document, [new_chunk])]
    )

    assert chunks[0].page_content == "Information récente"


def test_department_resolution_uses_prefix_and_filiere_slug():
    assert department_for_document("06_IIT_Genie_Civil.pdf", "genie-industriel") == "civil"
    assert department_for_document("12_ISB_Marketing.pdf") == "general"
    assert department_for_document("123_IIT_Genie_Civil.pdf", "genie-civil") == "civil"
    assert department_for_document(filiere_slug="genie-industriel") == "indus"
    assert department_for_document(filiere_slug="unknown-filiere") == "general"


def test_remove_document_matches_exact_filename_not_substring():
    class FakeStore:
        def get(self, include):
            return {
                "ids": ["IIT-001", "IIT-002"],
                "metadatas": [
                    {"document": "course_2.pdf"},
                    {"document": "course_12.pdf"},
                ],
            }

    class FakeKnowledgeBase:
        def __init__(self):
            self.db = FakeStore()
            self.deleted = []

        def delete_by_ids(self, ids):
            self.deleted.extend(ids)
            return len(ids)

    agent = AgenticRAG.__new__(AgenticRAG)
    agent.lock = Lock()
    agent.kb = FakeKnowledgeBase()

    assert agent.remove_document(2, "fichier", "course_2.pdf") == 1
    assert agent.kb.deleted == ["IIT-001"]


def test_add_chunks_rejects_an_id_owned_by_another_document():
    class FakeStore:
        def get(self, ids, include):
            return {
                "ids": ["IIT-001"],
                "metadatas": [{"document": "existing.pdf", "hash": "old"}],
            }

    knowledge_base = KnowledgeBase.__new__(KnowledgeBase)
    knowledge_base.db = FakeStore()
    knowledge_base.chunks = []
    knowledge_base.by_id = {}
    new_chunk = FakeDocument(
        "Nouvelle section",
        {"id": "IIT-001", "document": "new.pdf", "hash": "new"},
    )

    with pytest.raises(ValueError, match="déjà attribué à un autre document"):
        knowledge_base.add_chunks([new_chunk])


def test_add_chunks_replaces_old_in_memory_version(monkeypatch):
    class FakeStore:
        def get(self, ids, include):
            return {
                "ids": ["IIT-001"],
                "metadatas": [{"document": "same.pdf", "hash": "old"}],
            }

        def delete(self, ids):
            pass

        def add_documents(self, documents, ids):
            pass

    old_chunk = FakeDocument(
        "Ancienne version",
        {"id": "IIT-001", "document": "same.pdf", "hash": "old"},
    )
    new_chunk = FakeDocument(
        "Nouvelle version",
        {"id": "IIT-001", "document": "same.pdf", "hash": "new"},
    )
    knowledge_base = KnowledgeBase.__new__(KnowledgeBase)
    knowledge_base.db = FakeStore()
    knowledge_base.chunks = [old_chunk]
    knowledge_base.by_id = {"IIT-001": old_chunk}
    monkeypatch.setattr(knowledge_base, "_rebuild_bm25", lambda: None)

    result = knowledge_base.add_chunks([new_chunk])

    assert result == {"added": 0, "updated": 1}
    assert knowledge_base.chunks == [new_chunk]
    assert knowledge_base.by_id["IIT-001"] is new_chunk


def test_grade_accepts_boolean_strings_and_verify_keeps_uncertain_answer():
    agent = AgenticRAG.__new__(AgenticRAG)
    agent._ask_json = lambda _prompt, _fallback: {"sufficient": "true"}
    doc = FakeDocument("Contenu", {"id": "IIT-001"})
    grade = agent._grade({"question": "Question", "docs": [doc]})
    assert grade["sufficient"] is True

    agent._ask_json = lambda _prompt, _fallback: {"grounded": "false"}
    verification = agent._verify(
        {"docs": [doc], "answer": "Réponse utile"}
    )
    assert verification["steps"] == ["verify: False"]
    assert verification["answer"].startswith("Réponse utile")
    assert "à vérifier" in verification["answer"]

    agent._ask_json = lambda _prompt, fallback: fallback
    unverified = agent._verify({"docs": [doc], "answer": "Autre réponse"})
    assert unverified["steps"] == ["verify: False"]
    assert "à vérifier" in unverified["answer"]


def test_after_grade_generates_from_last_retrieval_if_passages_exist():
    state = {"sufficient": False, "attempts": 3, "docs": [FakeDocument("x", {})]}
    assert AgenticRAG._after_grade(state) == "generate"


def test_parse_json_accepts_embedded_json_and_uses_fallback_for_invalid_output():
    assert _parse_json('résultat: {"dept": "tic"}', {}) == {"dept": "tic"}
    assert _parse_json("not json", {"intent": "kb"}) == {"intent": "kb"}
