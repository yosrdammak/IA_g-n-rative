from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import main, rag_service, services
from app.database import Base
from app.models import Conversation, Message, Program


def test_rag_chat_saves_response_with_eligible_programs(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(main, "ensure_profile", lambda db, user: None)
    monkeypatch.setattr(
        services,
        "rank_by_compatibility",
        lambda programs, profile: [(programs[0], {"eligible": True, "score": 90})],
    )
    monkeypatch.setattr(
        main,
        "rag_answer",
        lambda *args, **kwargs: {
            "reply": "Réponse RAG",
            "sources": [],
            "steps": ["route: kb/any"],
            "mode": "rag",
        },
    )

    with Session(engine) as db:
        db.add(
            Program(
                name="Génie informatique",
                institution="IIT",
                category="Ingénierie",
                published=True,
            )
        )
        db.commit()

        response = main.rag_chat(
            main.RagChatIn(message="Quelle filière choisir ?"),
            u=SimpleNamespace(id=1),
            db=db,
        )

        assert response["reply"] == "Réponse RAG"
        assert response["steps"] == ["route: kb/any"]
        assert db.query(Conversation).count() == 1
        assert db.query(Message).count() == 2

    engine.dispose()


def test_legacy_rag_documents_route_uses_service_listing(monkeypatch):
    documents = [{"id": 1, "file_name": "01_general.pdf"}]
    monkeypatch.setattr(main, "list_rag_documents", lambda: documents)

    assert main.rag_documents() == documents


def test_guest_rag_chat_returns_processing_steps(monkeypatch):
    monkeypatch.setattr(
        main,
        "rag_answer",
        lambda *args, **kwargs: {
            "reply": "Réponse",
            "sources": [],
            "steps": ["route: kb/any", "retrieve[1]: 2 passages"],
            "mode": "rag",
        },
    )

    response = main.rag_chat_guest(main.RagChatIn(message="Question"))

    assert response["steps"] == ["route: kb/any", "retrieve[1]: 2 passages"]


def test_public_rag_documents_use_unique_download_urls_for_same_prefix(monkeypatch):
    documents = [
        {
            "id": 1,
            "file_name": "01_IIT_General.pdf",
            "dept_key": "general",
            "updated_at": "2026-12-05T00:00:00+00:00",
            "path": "iit.pdf",
        },
        {
            "id": 1,
            "file_name": "01_ISB_General.pdf",
            "dept_key": "general",
            "updated_at": "2026-12-05T00:00:00+00:00",
            "path": "isb.pdf",
        },
    ]
    monkeypatch.setattr(rag_service, "list_documents", lambda: documents)

    listed = rag_service.list_rag_documents()

    assert listed[0]["id"] == listed[1]["id"]
    assert listed[0]["document_key"] != listed[1]["document_key"]
    assert listed[0]["download_url"] != listed[1]["download_url"]
    assert rag_service.rag_document_path_by_name("01_ISB_General.pdf") == "isb.pdf"
