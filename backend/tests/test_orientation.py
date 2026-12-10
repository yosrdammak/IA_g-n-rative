import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import main, orientation
from app.database import Base, get_db
from app.models import Program, User
from app.security import token


@pytest.fixture
def client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        candidate = User(email="candidate@example.test", full_name="Test", password_hash="unused")
        db.add(candidate)
        db.flush()
        headers = {"Authorization": f"Bearer {token(candidate)}"}

        def program(name, **changes):
            fields = {
                "name": name,
                "institution": "IIT",
                "category": "Ingénierie",
                "description": "Informatique data logiciel",
                "published": True,
                "accepted_bac_sections": ["informatique"],
                "min_average": 14,
                "key_subjects": ["mathematiques"],
                "annual_tuition": 3000,
                "duration_years": 3,
                "city": "Sfax",
                "learning_style": "pratique",
            }
            return Program(**(fields | changes))

        db.add_all([
            program("Génie logiciel"),
            program("Data appliquée", description="Data", annual_tuition=2900),
            program("Budget hors limite", annual_tuition=5000),
            program("Section incompatible", accepted_bac_sections=["lettres"]),
            program("Moyenne insuffisante", min_average=21),
            program("Campus éloigné", city="Tunis"),
            program("Études trop longues", duration_years=5),
            program("Brouillon", published=False),
        ])
        db.commit()

    def session_override():
        with Session(engine) as db:
            yield db

    def llm_not_expected(*args, **kwargs):
        pytest.fail("Le conseil personnalisé doit utiliser le catalogue")

    monkeypatch.setitem(main.app.dependency_overrides, get_db, session_override)
    monkeypatch.setattr(main, "rag_answer", llm_not_expected)
    monkeypatch.setattr(main, "chat_reply", llm_not_expected)
    http = TestClient(main.app)
    http.headers.update(headers)
    yield http, engine
    http.close()
    engine.dispose()


def set_profile(http, **updates):
    fields = {
        "interests": "informatique data logiciel",
        "bac_section": "informatique",
        "bac_average": 20,
        "subject_grades": {"mathematiques": 20},
        "max_budget": 3200,
        "study_duration": 3,
        "city": "Sfax",
        "learning_style": "pratique",
    }
    response = http.put("/api/profile", json=fields | updates)
    assert response.status_code == 200, response.text


def test_recommendations_use_published_programs_and_candidate_constraints(client):
    http, _ = client
    set_profile(http)
    result = http.get("/api/recommendations").json()
    assert result["status"] == "ready"
    assert result["missing_profile_fields"] == []
    assert [item["program"]["name"] for item in result["recommendations"]] == [
        "Génie logiciel", "Data appliquée"
    ]
    assert result["recommendations"][0]["score"] == 100
    excluded = {item["program"]["name"]: item["reasons"] for item in result["excluded"]}
    assert set(excluded) == {
        "Budget hors limite", "Section incompatible", "Moyenne insuffisante",
        "Campus éloigné", "Études trop longues",
    }
    for name, keyword in (
        ("Budget hors limite", "budget"), ("Section incompatible", "Section"),
        ("Moyenne insuffisante", "Moyenne"), ("Campus éloigné", "Tunis"),
        ("Études trop longues", "Durée"),
    ):
        assert keyword in excluded[name][0]


@pytest.mark.parametrize("path", ["/api/rag/chat", "/api/chat"])
def test_personalized_chat_respects_current_profile_and_tool_limit(client, monkeypatch, path):
    http, _ = client
    monkeypatch.setattr(orientation, "ORIENTATION_MAX_RECOMMENDATIONS", 1)
    set_profile(http, preferred_language="en")
    result = http.post(path, json={"message": "Which program would you recommend for my profile?"})
    assert result.status_code == 200, result.text
    answer = result.json()
    assert answer["mode"] == "orientation"
    assert "Génie logiciel" in answer["reply"]
    assert "Data appliquée" not in answer["reply"]
    assert "The institution makes the admission decision." in answer["reply"]
    if path == "/api/rag/chat":
        assert answer["steps"] == ["consult_published_programs"]
    assert len(http.get("/api/recommendations").json()["recommendations"]) == 1

    set_profile(http, max_budget=2950)
    updated = http.post(path, json={
        "message": "Quelles formations correspondent à mon profil ?",
        "conversation_id": answer["conversation_id"],
    }).json()
    assert "Data appliquée" in updated["reply"]
    assert "Génie logiciel" not in updated["reply"]
    history = http.get("/api/conversations").json()
    assert len(history) == 1
    assert len(history[0]["messages"]) == 4


def test_orientation_handles_empty_profile_no_match_and_empty_catalogue(client):
    http, engine = client
    result = http.get("/api/recommendations").json()
    assert result["status"] == "profile_required"
    assert result["recommendations"] == []
    missing = http.post("/api/rag/chat", json={"message": "Quelle filière choisir ?"}).json()
    assert "Complétez Mon profil" in missing["reply"]

    set_profile(http, max_budget=0, bac_average=0)
    result = http.get("/api/recommendations").json()
    assert result["status"] == "no_match"
    assert result["missing_profile_fields"] == []
    assert result["recommendations"] == []
    assert "Aucune formation publiée ne satisfait" in http.post(
        "/api/rag/chat", json={"message": "Quelle filière choisir ?"}
    ).json()["reply"]

    with Session(engine) as db:
        for program in db.query(Program).all():
            program.published = False
        db.commit()
    assert http.get("/api/recommendations").json()["status"] == "catalogue_empty"
