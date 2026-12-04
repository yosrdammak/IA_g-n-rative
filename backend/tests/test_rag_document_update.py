import asyncio
from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import main
from app.database import Base
from app.models import Filiere, RagDocument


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
