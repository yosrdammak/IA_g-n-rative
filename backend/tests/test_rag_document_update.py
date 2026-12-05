import asyncio
from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import converter_iit, main
from app.database import Base
from app.models import Filiere, RagDocument


def test_restore_missing_rag_documents_from_database(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)

    existing_path = tmp_path / "filieres" / "genie-info" / "existing.pdf"
    existing_path.parent.mkdir(parents=True)
    existing_path.write_bytes(b"keep existing file")

    with Session(engine) as db:
        filiere = Filiere(slug="genie-info", label="Génie informatique", etablissement="IIT")
        db.add(filiere)
        db.flush()
        db.add_all(
            [
                RagDocument(
                    filiere_id=filiere.id,
                    titre="Missing",
                    doc_type="fichier",
                    file_path="filieres/genie-info/missing.pdf",
                    file_content=b"restore this file",
                ),
                RagDocument(
                    filiere_id=filiere.id,
                    titre="Existing",
                    doc_type="fichier",
                    file_path="filieres/genie-info/existing.pdf",
                    file_content=b"do not overwrite",
                ),
            ]
        )
        db.commit()

        assert main._restore_missing_rag_documents(db) == 1

    assert (tmp_path / "filieres" / "genie-info" / "missing.pdf").read_bytes() == b"restore this file"
    assert existing_path.read_bytes() == b"keep existing file"
    engine.dispose()


def test_update_rag_document_replaces_file_and_keeps_it_when_omitted(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "RAG_DOCS_ROOT", tmp_path / "filieres")
    monkeypatch.setattr(main, "_doc_out", lambda doc: {"id": doc.id, "file_path": doc.file_path})

    old_path = tmp_path / "old.pdf"
    old_path.write_bytes(b"old file")

    def store_file(filename, content, filiere_slug, doc_title=None):
        stored_path = tmp_path / "filieres" / filiere_slug / "replacement.pdf"
        stored_path.parent.mkdir(parents=True, exist_ok=True)
        stored_path.write_bytes(content)
        return str(stored_path.relative_to(tmp_path)), stored_path, content

    monkeypatch.setattr(main, "_store_uploaded_file", store_file)

    with Session(engine) as db:
        filiere = Filiere(slug="genie-info", label="Génie informatique", etablissement="IIT")
        db.add(filiere)
        db.flush()
        document = RagDocument(
            filiere_id=filiere.id,
            titre="Ancien titre",
            categorie="Admission",
            doc_type="fichier",
            file_path="old.pdf",
            file_content=b"old file",
            extrait="old.pdf",
            statut="indexé",
        )
        db.add(document)
        db.commit()
        document_id = document.id

        updated = asyncio.run(main.update_rag_document(
            doc_id=document_id,
            background_tasks=main.BackgroundTasks(),
            titre="Nouveau titre",
            categorie="Admission",
            source_url="",
            filiere_id=filiere.id,
            option_id=None,
            file=UploadFile(filename="replacement.txt", file=BytesIO(b"new file")),
            u=None,
            db=db,
        ))

        assert Path(updated["file_path"]) == Path("filieres") / "genie-info" / "replacement.pdf"
        assert not old_path.exists()
        assert document.file_content == b"new file"
        assert document.doc_type == "fichier"
        assert document.statut == "pending"

        asyncio.run(main.update_rag_document(
            doc_id=document_id,
            background_tasks=main.BackgroundTasks(),
            titre="Titre modifié",
            categorie="Admission",
            source_url="",
            filiere_id=filiere.id,
            option_id=None,
            file=None,
            u=None,
            db=db,
        ))
        assert Path(document.file_path) == Path("filieres") / "genie-info" / "replacement.pdf"
        assert document.file_content == b"new file"

    engine.dispose()


def test_store_upload_accepts_any_numeric_filename_prefix(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "RAG_DOCS_ROOT", tmp_path / "filieres")

    def convert_file(filename, content, target_pdf_path, doc_title=None):
        target_pdf_path.write_bytes(b"%PDF-1.7 converted")
        return b"%PDF-1.7 converted"

    monkeypatch.setattr(converter_iit, "convert_and_standardize_file", convert_file)

    relative_path, stored_path, _content = main._store_uploaded_file(
        "12_ISB_Marketing.pdf", b"%PDF-1.7 source", "marketing"
    )

    assert Path(relative_path).name.startswith("12_ISB_Marketing-")
    assert stored_path.is_file()
