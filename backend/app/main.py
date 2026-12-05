import os
import re
import mimetypes
import logging
import secrets
import time
from uuid import uuid4
from datetime import datetime, timezone
from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI, Depends, HTTPException, Request, UploadFile, File, Form, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response

from pathlib import Path
from .agentic_rag import DEPARTMENTS, DATA_DIR
from .config import CORS_ORIGINS, GOOGLE_CLIENT_ID

RAG_DOCS_ROOT = DATA_DIR / "filieres"
from .seed import seed_demo
from .services import (
    chat_reply,
    rank_by_compatibility,
    BAC_SECTIONS,
    SUBJECTS,
    SECTION_SUBJECTS,
)
from .rag_service import (
    list_rag_documents,
    rag_answer,
    rag_index_document,
    rag_index_text,
    rag_remove_document,
    rag_document_path,
    rag_document_path_by_name,
    rag_status as get_rag_status,
    rebuild_index,
)
from .agentic_rag import department_for_document
from pydantic import BaseModel, Field, ConfigDict
from typing import Annotated, Literal, Optional
from .database import get_db, SessionLocal
from .models import (
    User,
    Program,
    Profile,
    Conversation,
    Message,
    Application,
    Quiz,
    Appointment,
)
from .security import hash_password, verify_password, token, current_user, staff


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema is managed by Alembic (see README and Docker CMD).
    with SessionLocal() as db:
        _restore_missing_rag_documents(db)
    if os.getenv("SEED_DEMO", "false").lower() == "true":
        with SessionLocal() as db:
            seed_demo(db)
    yield
 


app = FastAPI(title="SmartCampus AI API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError):
    # The frontend displays detail as a string; never echo passwords from input.
    details = "; ".join(
        ".".join(str(p) for p in error["loc"][1:]) + ": " + error["msg"]
        for error in exc.errors()
    )
    return JSONResponse(
        status_code=422, content={"detail": "Données invalides : " + details}
    )


class InputModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Register(InputModel):
    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    model_config = ConfigDict(str_strip_whitespace=False, extra="forbid")


class Login(InputModel):
    email: str
    password: str
    model_config = ConfigDict(str_strip_whitespace=False, extra="forbid")


class GoogleAuthIn(InputModel):
    credential: str = Field(min_length=10, max_length=4096)


BacSection = Literal[tuple(BAC_SECTIONS)]
Subject = Literal[tuple(SUBJECTS)]
Grade = Annotated[float, Field(ge=0, le=20)]


LEARNING_STYLES = {
    "pratique": "Plutôt pratique (projets, stages, technologie appliquée)",
    "theorique": "Plutôt théorique (fondamentaux, sciences, recherche)",
    "mixte": "Équilibré (théorie et pratique)",
}
CAMPUSES = [
    {"value": "Campus El Ons", "label": "Campus El Ons (IIT)"},
    {"value": "Campus Mharza", "label": "Campus Mharza (IIT)"},
    {"value": "Campus El OnsISB", "label": "Campus El Ons (ISB)"},
]
CITIES = ["Campus El Ons", "Campus Mharza", "Campus El OnsISB", "Sfax", "Tunis"]
POPULAR_INTERESTS = [
    {"id": "ai_data", "label": "Intelligence Artificielle & Data", "icon": "🤖"},
    {"id": "software_web", "label": "Génie Logiciel & Web", "icon": "💻"},
    {"id": "cybersecurity", "label": "Cybersécurité & Réseaux", "icon": "🔒"},
    {"id": "cloud_devops", "label": "Cloud & DevOps", "icon": "☁️"},
    {"id": "embedded_iot", "label": "Systèmes Embarqués & IoT", "icon": "⚙️"},
    {"id": "management", "label": "Management & Entrepreneuriat", "icon": "📈"},
    {"id": "finance", "label": "Finance & Banque", "icon": "📊"},
    {"id": "marketing", "label": "Marketing Digital & Business", "icon": "🎯"},
    {"id": "math_physics", "label": "Mathématiques & Sciences", "icon": "📐"},
    {"id": "commerce", "label": "Commerce International", "icon": "🌐"},
]


class ProfileIn(InputModel):
    academic_level: str = Field(default="", max_length=120)
    interests: str = Field(default="", max_length=1000)
    goals: str = Field(default="", max_length=1000)
    preferred_language: str = "fr"
    bac_section: Optional[BacSection] = None
    bac_year: Optional[int] = Field(default=None, ge=1980)
    bac_average: Optional[Grade] = None
    subject_grades: dict[Subject, Grade] = Field(default_factory=dict)
    max_budget: Optional[float] = Field(default=None, ge=0)
    study_duration: Optional[int] = Field(default=None, ge=1, le=10)
    city: Optional[str] = Field(default=None, max_length=80)
    learning_style: Optional[str] = Field(default=None, max_length=40)
    optional_subject_name: Optional[str] = Field(default=None, max_length=80)


class ChatIn(InputModel):
    message: str = Field(min_length=1, max_length=3000)
    conversation_id: Optional[int] = None


class ApplicationIn(InputModel):
    program_id: int
    phone: str = Field(min_length=6, max_length=30)
    consent: bool


class AnswersIn(InputModel):
    answers: list[int]


class AppointmentIn(InputModel):
    scheduled_at: datetime


def user_out(u):
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role}


PROFILE_FIELDS = (
    "academic_level",
    "interests",
    "goals",
    "preferred_language",
    "bac_section",
    "bac_year",
    "bac_average",
    "subject_grades",
    "max_budget",
    "study_duration",
    "city",
    "learning_style",
    "optional_subject_name",
)


def program_out(x):
    data = {
        k: getattr(x, k)
        for k in (
            "id",
            "name",
            "institution",
            "category",
            "description",
            "prerequisites",
            "outcomes",
            "published",
            "min_average",
            "annual_tuition",
            "duration_years",
            "city",
            "learning_style",
        )
    }
    data["accepted_bac_sections"] = x.accepted_bac_sections or []
    data["key_subjects"] = x.key_subjects or []
    return data


def application_out(a):
    return {
        "id": a.id,
        "program_id": a.program_id,
        "user_id": a.user_id,
        "status": a.status,
        "phone": a.phone,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def owned(db, model, id, user, key="user_id"):
    obj = db.get(model, id)
    if not obj or getattr(obj, key) != user.id:
        raise HTTPException(404, "Ressource introuvable")
    return obj


def ensure_profile(db, user):
    profile = db.query(Profile).filter_by(user_id=user.id).first()
    if profile is None:
        profile = Profile(
            user_id=user.id,
            academic_level="",
            interests="",
            goals="",
            preferred_language="fr",
        )
        db.add(profile)
        db.commit()
    return profile


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "chat_provider": os.getenv("CHAT_PROVIDER", "catalogue")}


@app.get("/")
def root():
    return {"status": "SmartCampus Backend is running!", "docs": "/docs"}


@app.post("/api/auth/register", status_code=201)
def register(v: Register, db: Session = Depends(get_db)):
    email = v.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "Adresse email invalide")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "Email déjà utilisé")
    if len(v.full_name.strip()) < 2:
        raise HTTPException(422, "Nom complet invalide")
    u = User(
        email=email,
        full_name=v.full_name.strip(),
        password_hash=hash_password(v.password),
        role="candidate",
    )
    db.add(u)
    try:
        db.flush()
        db.add(Profile(user_id=u.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email déjà utilisé")
    db.refresh(u)
    return {"access_token": token(u), "token_type": "bearer", "user": user_out(u)}


@app.post("/api/auth/login")
def login(v: Login, db: Session = Depends(get_db)):
    u = db.query(User).filter(User.email == v.email.strip().lower()).first()
    if not u or not verify_password(v.password, u.password_hash):
        raise HTTPException(401, "Identifiants incorrects")
    return {"access_token": token(u), "token_type": "bearer", "user": user_out(u)}


@app.get("/api/auth/me")
def me(u: User = Depends(current_user)):
    return user_out(u)


@app.get("/api/auth/google/config")
def google_auth_config():
    return {"enabled": bool(GOOGLE_CLIENT_ID), "client_id": GOOGLE_CLIENT_ID}


@app.post("/api/auth/google")
def google_auth(v: GoogleAuthIn, db: Session = Depends(get_db)):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(
            503,
            "Connexion Google non configurée sur le serveur (GOOGLE_CLIENT_ID manquant).",
        )
    try:
        resp = httpx.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": v.credential},
            timeout=8.0,
        )
    except httpx.HTTPError:
        raise HTTPException(502, "Impossible de vérifier le jeton Google")
    if resp.status_code != 200:
        raise HTTPException(401, "Jeton Google invalide ou expiré")

    info = resp.json()
    if info.get("aud") != GOOGLE_CLIENT_ID:
        raise HTTPException(401, "Jeton Google non autorisé pour cette application")
    if str(info.get("email_verified", "")).lower() != "true":
        raise HTTPException(401, "Adresse email Google non vérifiée")

    email = (info.get("email") or "").strip().lower()
    if not email or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(401, "Adresse email introuvable dans le compte Google")

    full_name = (info.get("name") or email.split("@")[0]).strip()[:150] or "Candidat"
    u = db.query(User).filter(User.email == email).first()
    if not u:
        u = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role="candidate",
        )
        db.add(u)
        try:
            db.flush()
            db.add(Profile(user_id=u.id))
            db.commit()
        except IntegrityError:
            db.rollback()
            u = db.query(User).filter(User.email == email).first()
            if not u:
                raise HTTPException(409, "Impossible de créer le compte Google")
        else:
            db.refresh(u)

    return {"access_token": token(u), "token_type": "bearer", "user": user_out(u)}


@app.get("/api/programs")
def programs(db: Session = Depends(get_db)):
    return [
        program_out(x)
        for x in db.query(Program)
        .filter(Program.published.is_(True))
        .order_by(Program.name)
        .all()
    ]


@app.get("/api/profile")
def get_profile(u: User = Depends(current_user), db: Session = Depends(get_db)):
    p = ensure_profile(db, u)
    data = {k: getattr(p, k) for k in PROFILE_FIELDS}
    data["subject_grades"] = p.subject_grades or {}
    return data


@app.get("/api/profile/options")
def profile_options():
    return {
        "bac_sections": [{"value": k, "label": v} for k, v in BAC_SECTIONS.items()],
        "subjects": [{"value": k, "label": v} for k, v in SUBJECTS.items()],
        "section_subjects": SECTION_SUBJECTS,
        "learning_styles": [{"value": k, "label": v} for k, v in LEARNING_STYLES.items()],
        "campuses": CAMPUSES,
        "cities": CITIES,
        "popular_interests": POPULAR_INTERESTS,
    }


@app.put("/api/profile")
def update_profile(
    v: ProfileIn, u: User = Depends(current_user), db: Session = Depends(get_db)
):
    p = ensure_profile(db, u)
    if v.preferred_language not in ("fr", "en"):
        raise HTTPException(422, "Langue non prise en charge")
    if v.bac_year is not None and v.bac_year > datetime.now(timezone.utc).year + 1:
        raise HTTPException(422, "Année du bac invalide")
    data = v.model_dump()
    if data["bac_average"] is not None:
        data["bac_average"] = round(data["bac_average"], 2)
    data["subject_grades"] = {k: round(g, 2) for k, g in v.subject_grades.items()}
    for field, value in data.items():
        setattr(p, field, value)
    db.commit()
    return {"message": "Profil mis à jour"}


@app.get("/api/recommendations")
def recommendations(u: User = Depends(current_user), db: Session = Depends(get_db)):
    p = ensure_profile(db, u)
    ranked = rank_by_compatibility(
        db.query(Program).filter_by(published=True).all(), p
    )
    missing = [
        label
        for label, value in (
            ("section du bac", p.bac_section),
            ("moyenne du bac", p.bac_average),
            ("notes par matière", p.subject_grades),
        )
        if not value
    ]
    return {
        "method": "compatibility",
        "disclaimer": "Compatibilité indicative (intérêts, section, moyenne et notes). Les seuils sont indicatifs ; seule l’administration décide de l’admission.",
        "missing_profile_fields": missing,
        "recommendations": [
            {"program": program_out(pr), **c} for pr, c in ranked if c["eligible"]
        ][:3],
        "excluded": [
            {"program": program_out(pr), "reasons": c["ineligibility_reasons"]}
            for pr, c in ranked
            if not c["eligible"]
        ],
    }


@app.get("/api/conversations")
def conversations(u: User = Depends(current_user), db: Session = Depends(get_db)):
    result = []
    for c in (
        db.query(Conversation)
        .filter_by(user_id=u.id)
        .order_by(Conversation.id.desc())
        .all()
    ):
        msgs = (
            db.query(Message).filter_by(conversation_id=c.id).order_by(Message.id).all()
        )
        result.append(
            {
                "id": c.id,
                "messages": [
                    {
                        "sender": m.sender,
                        "text": m.text,
                        "generation_seconds": m.generation_seconds,
                    }
                    for m in msgs
                ],
            }
        )
    return result


@app.post("/api/chat")
def chat(v: ChatIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c = (
        owned(db, Conversation, v.conversation_id, u)
        if v.conversation_id
        else Conversation(user_id=u.id)
    )
    if c.id is None:
        db.add(c)
        db.flush()
    history = (
        db.query(Message)
        .filter_by(conversation_id=c.id)
        .order_by(Message.id.desc())
        .limit(10)
        .all()[::-1]
    )
    programs = db.query(Program).filter_by(published=True).order_by(Program.id).all()
    t0 = time.perf_counter()
    reply, mode = chat_reply(v.message, history, programs, ensure_profile(db, u))
    gen_sec = round(time.perf_counter() - t0, 1)
    db.add(Message(conversation_id=c.id, sender="user", text=v.message))
    db.add(
        Message(
            conversation_id=c.id,
            sender="assistant",
            text=reply,
            generation_seconds=gen_sec,
        )
    )
    db.commit()
    return {
        "conversation_id": c.id,
        "reply": reply,
        "mode": mode,
        "generation_seconds": gen_sec,
    }


@app.post("/api/applications", status_code=201)
def apply(
    v: ApplicationIn, u: User = Depends(current_user), db: Session = Depends(get_db)
):
    if not v.consent:
        raise HTTPException(422, "Consentement requis")
    pr = db.get(Program, v.program_id)
    if not pr or not pr.published:
        raise HTTPException(404, "Formation indisponible")
    if db.query(Application).filter_by(user_id=u.id, program_id=pr.id).first():
        raise HTTPException(409, "Vous avez déjà candidaté à cette formation")
    a = Application(user_id=u.id, program_id=pr.id, phone=v.phone, consent=True)
    db.add(a)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Vous avez déjà candidaté à cette formation")
    db.refresh(a)
    return application_out(a)


@app.get("/api/applications")
def my_applications(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [
        application_out(a)
        for a in db.query(Application)
        .filter_by(user_id=u.id)
        .order_by(Application.id.desc())
        .all()
    ]


# Illustrative quiz only: never present it as an official IIT/ISB assessment.
QUESTIONS = [
    {
        "question": "Une bonne orientation doit-elle vérifier les prérequis ?",
        "options": ["Oui", "Non"],
        "answer": 0,
    },
    {
        "question": "Quel acteur valide une décision académique officielle ?",
        "options": ["Le chatbot seul", "Le responsable habilité"],
        "answer": 1,
    },
    {
        "question": "Peut-on modifier les informations de son profil ?",
        "options": ["Oui", "Non"],
        "answer": 0,
    },
]


@app.post("/api/applications/{application_id}/quiz")
def create_quiz(
    application_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)
):
    owned(db, Application, application_id, u)
    q = db.query(Quiz).filter_by(application_id=application_id).first()
    if not q:
        q = Quiz(application_id=application_id, questions=QUESTIONS)
        db.add(q)
        db.commit()
        db.refresh(q)
    return {
        "id": q.id,
        "questions": [
            {"question": x["question"], "options": x["options"]} for x in q.questions
        ],
        "score": q.score,
    }


@app.post("/api/quizzes/{quiz_id}/submit")
def submit_quiz(
    quiz_id: int,
    v: AnswersIn,
    u: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = db.get(Quiz, quiz_id)
    if not q:
        raise HTTPException(404, "QCM introuvable")
    owned(db, Application, q.application_id, u)
    if q.score is not None:
        raise HTTPException(409, "QCM déjà soumis")
    if len(v.answers) != len(q.questions) or any(
        not isinstance(a, int) or a < 0 or a >= len(q.questions[i]["options"])
        for i, a in enumerate(v.answers)
    ):
        raise HTTPException(422, "Réponses invalides")
    q.answers = v.answers
    q.score = sum(a == q.questions[i]["answer"] for i, a in enumerate(v.answers))
    db.commit()
    return {
        "score": q.score,
        "total": len(q.questions),
        "note": "QCM de démonstration uniquement",
    }


@app.post("/api/applications/{application_id}/appointment")
def request_appointment(
    application_id: int,
    v: AppointmentIn,
    u: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    owned(db, Application, application_id, u)
    when = v.scheduled_at
    if when.tzinfo is None:
        raise HTTPException(422, "Fuseau horaire obligatoire")
    if when <= datetime.now(timezone.utc):
        raise HTTPException(422, "Date future requise")
    if db.query(Appointment).filter_by(application_id=application_id).first():
        raise HTTPException(409, "Rendez-vous déjà demandé")
    ap = Appointment(
        application_id=application_id, scheduled_at=when, status="requested"
    )
    db.add(ap)
    db.commit()
    db.refresh(ap)
    return {
        "id": ap.id,
        "status": ap.status,
        "scheduled_at": ap.scheduled_at.isoformat(),
        "note": "Demande uniquement; aucun créneau officiel réservé.",
    }


@app.get("/api/dashboard")
def dashboard(u: User = Depends(staff), db: Session = Depends(get_db)):
    query = db.query(Application)
    if u.role in ("academic_iit", "academic_isb"):
        institution = "IIT" if u.role == "academic_iit" else "ISB"
        query = query.join(Program, Application.program_id == Program.id).filter(
            Program.institution == institution
        )
    apps = query.order_by(Application.id.desc()).all()
    return {
        "applications": [application_out(a) for a in apps],
        "total_applications": len(apps),
        "status_counts": {
            s: sum(a.status == s for a in apps) for s in set(a.status for a in apps)
        },
    }


class ProgramIn(InputModel):
    name: str = Field(min_length=2, max_length=200)
    institution: str = Field(pattern="^(IIT|ISB)$")
    category: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=10000)
    prerequisites: str = Field(default="", max_length=10000)
    outcomes: str = Field(default="", max_length=10000)
    published: bool = False
    accepted_bac_sections: list[BacSection] = Field(default_factory=list)
    min_average: Optional[Grade] = None
    key_subjects: list[Subject] = Field(default_factory=list)
    annual_tuition: Optional[float] = Field(default=None, ge=0)
    duration_years: Optional[int] = Field(default=None, ge=1, le=10)
    city: Optional[str] = Field(default="Sfax", max_length=80)
    learning_style: Optional[str] = Field(default="mixte", max_length=40)


def can_manage_program(u, institution):
    if u.role not in ("admin", "direction", "academic_iit", "academic_isb"):
        raise HTTPException(403, "Gestion des formations non autorisée")
    if u.role.startswith("academic_") and u.role != "academic_" + institution.lower():
        raise HTTPException(403, "Établissement non autorisé")


@app.get("/api/admin/programs")
def admin_programs(u: User = Depends(staff), db: Session = Depends(get_db)):
    query = db.query(Program)
    if u.role in ("academic_iit", "academic_isb"):
        query = query.filter_by(institution=u.role.split("_")[1].upper())
    return [program_out(p) for p in query.order_by(Program.id).all()]


@app.post("/api/admin/programs", status_code=201)
def create_program(
    v: ProgramIn, u: User = Depends(staff), db: Session = Depends(get_db)
):
    can_manage_program(u, v.institution)
    program = Program(**v.model_dump())
    db.add(program)
    db.commit()
    db.refresh(program)
    return program_out(program)


@app.put("/api/admin/programs/{program_id}")
def update_program(
    program_id: int,
    v: ProgramIn,
    u: User = Depends(staff),
    db: Session = Depends(get_db),
):
    program = db.get(Program, program_id)
    if not program:
        raise HTTPException(404, "Formation introuvable")
    can_manage_program(u, program.institution)
    can_manage_program(u, v.institution)
    for field, value in v.model_dump().items():
        setattr(program, field, value)
    db.commit()
    return program_out(program)


# ---------------------------------------------------------------------------
# RAG — Assistant IIT Sfax avec base de connaissances (ChromaDB + Ollama)
# ---------------------------------------------------------------------------


class RagChatIn(InputModel):
    message: str = Field(min_length=1, max_length=3000)
    conversation_id: Optional[int] = None


@app.get("/api/rag/status")
def rag_status():
    """Vérifie si le service RAG (Ollama + ChromaDB) est disponible."""
    return get_rag_status()
@app.get("/api/rag/departments")
def rag_departments():
    return DEPARTMENTS


@app.get("/api/rag/documents")
def rag_documents():
    return list_rag_documents()


@app.get("/api/rag/documents/{document_id}/file")
def rag_document_file(document_id: str):
    path = (
        rag_document_path(int(document_id))
        if document_id.isdigit()
        else rag_document_path_by_name(document_id)
    )
    if path is None:
        raise HTTPException(404, "Document RAG introuvable")
    return FileResponse(path, media_type="application/pdf", filename=path.name)

@app.post("/api/rag/chat")
def rag_chat(
    v: RagChatIn,
    u: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """
    Endpoint de chat RAG pour les utilisateurs connectés.
    Utilise ChromaDB (IIT Sfax knowledge base) + llama3.2:3b via Ollama.
    La conversation est sauvegardée en base avec mode='rag'.
    """
    # Créer ou récupérer la conversation
    c = (
        owned(db, Conversation, v.conversation_id, u)
        if v.conversation_id
        else Conversation(user_id=u.id)
    )
    if c.id is None:
        db.add(c)
        db.flush()

    # Profil utilisateur — SA-65/66 : injection dans l'agent pour personnalisation
    profile = ensure_profile(db, u)
    language = profile.preferred_language if profile else "fr"

    # SA-66 — Construire le texte du profil candidat à injecter dans le prompt
    candidate_profile_text = None
    if profile:
        parts = []
        if profile.bac_section:
            from .services import BAC_SECTIONS
            label = BAC_SECTIONS.get(profile.bac_section, profile.bac_section)
            parts.append(f"- Section du bac : {label}")
        if profile.bac_average is not None:
            parts.append(f"- Moyenne du bac : {profile.bac_average}/20")
        if profile.interests:
            parts.append(f"- Centres d'intérêt : {profile.interests}")
        if profile.goals:
            parts.append(f"- Objectif professionnel : {profile.goals}")
        if profile.max_budget:
            parts.append(f"- Budget annuel max : {profile.max_budget} DT")
        if profile.study_duration:
            parts.append(f"- Durée souhaitée : {profile.study_duration} ans")
        if profile.city:
            parts.append(f"- Ville préférée : {profile.city}")
        if profile.learning_style:
            parts.append(f"- Style d'apprentissage : {profile.learning_style}")
        if parts:
            candidate_profile_text = "\n".join(parts)

    # SA-65 — Consulter les formations compatibles si question d'orientation
    compatible_programs_text = None
    orientation_keywords = ["formation", "programme", "orientation", "recommand",
                            "éligible", "compatible", "choisir", "filière", "étude",
                            "cycle", "ingénieur", "licence", "prépa"]
    if any(kw in v.message.lower() for kw in orientation_keywords):
        try:
            programs = db.query(Program).filter_by(published=True).all()
            from .services import rank_by_compatibility
            ranked = rank_by_compatibility(programs, profile)
            eligible = [
                (program, compatibility)
                for program, compatibility in ranked
                if compatibility["eligible"]
            ][:3]
            if eligible:
                prog_lines = []
                for program, compatibility in eligible:
                    line = (
                        f"- {program.institution} — {program.name} "
                        f"(score {compatibility['score']}%"
                    )
                    if program.annual_tuition:
                        line += f", {program.annual_tuition} DT/an"
                    if program.duration_years:
                        line += f", {program.duration_years} ans"
                    line += ")"
                    prog_lines.append(line)
                compatible_programs_text = "\n".join(prog_lines)
        except Exception:
            pass  # Non bloquant

    # Appel RAG avec profil et formations injectés
    t0 = time.perf_counter()
    result = rag_answer(
        v.message,
        language=language,
        candidate_profile=candidate_profile_text,
        compatible_programs=compatible_programs_text,
    )
    gen_sec = round(time.perf_counter() - t0, 1)

    # Sauvegarder dans la conversation
    db.add(Message(conversation_id=c.id, sender="user", text=v.message))
    db.add(
        Message(
            conversation_id=c.id,
            sender="assistant",
            text=result["reply"],
            generation_seconds=gen_sec,
        )
    )
    db.commit()

    return {
        "conversation_id": c.id,
        "reply": result["reply"],
        "sources": result["sources"],
        "steps": result.get("steps", []),
        "mode": result["mode"],
        "generation_seconds": gen_sec,
    }


@app.post("/api/rag/chat/guest")
def rag_chat_guest(v: RagChatIn):
    """
    Endpoint RAG pour les visiteurs non connectés (pas de sauvegarde en DB).
    """
    t0 = time.perf_counter()
    result = rag_answer(v.message, language="fr")
    gen_sec = round(time.perf_counter() - t0, 1)
    return {
        "reply": result["reply"],
        "sources": result["sources"],
        "steps": result.get("steps", []),
        "mode": result["mode"],
        "generation_seconds": gen_sec,
    }


@app.post("/api/rag/rebuild")
def rag_rebuild(u: User = Depends(staff)):
    """
    Reconstruit l'index vectoriel depuis le PDF source.
    Réservé aux administrateurs.
    """
    if u.role not in ("admin", "direction"):
        raise HTTPException(403, "Reconstruction de l'index réservée aux administrateurs")
    result = rebuild_index()
    if not result["success"]:
        raise HTTPException(500, f"Échec de la reconstruction : {result.get('error')}")
    return {"message": "Index RAG reconstruit avec succès", **result}


# ---------------------------------------------------------------------------
# SA-56 / SA-58 — Évaluation de la qualité du système RAG
# Les questions sont dans backend/data/rag_eval_questions.json (SA-57 ✅ fait)
# ---------------------------------------------------------------------------

import unicodedata as _unicodedata  # noqa: E402

def _normalize_text(text: str) -> str:
    """Normalise le texte pour la comparaison de mots-clés (minuscule, sans accents)."""
    return "".join(
        c for c in _unicodedata.normalize("NFKD", text.lower())
        if not _unicodedata.combining(c)
    )


@app.post("/api/rag/eval")
def rag_eval(u: User = Depends(staff)):
    """
    SA-56 / SA-58 — Lance l'évaluation automatique du RAG sur les 15 questions
    préparées dans rag_eval_questions.json (SA-57).

    Pour chaque question :
    - Appelle rag_answer()
    - Vérifie la présence des mots-clés attendus dans la réponse
    - Calcule un score 0–100 par question
    - Retourne un rapport global avec recommandations
    """
    import json as _json
    from pathlib import Path as _P

    if u.role not in ("admin", "direction"):
        raise HTTPException(403, "Évaluation réservée aux administrateurs")

    # Charger les questions (SA-57 — déjà fait)
    questions_path = _P(__file__).resolve().parents[1] / "data" / "rag_eval_questions.json"
    if not questions_path.exists():
        raise HTTPException(500, "Fichier rag_eval_questions.json introuvable dans backend/data/")

    with open(questions_path, encoding="utf-8") as f:
        questions = _json.load(f)

    results = []
    total_score = 0
    categories_scores: dict[str, list[float]] = {}

    for q in questions:
        q_id = q["id"]
        question_text = q["question"]
        keywords = q.get("keywords", [])
        categorie = q.get("categorie", "Général")

        # Appel RAG
        try:
            rag_result = rag_answer(question_text, language="fr")
            reply = rag_result.get("reply", "")
            sources = rag_result.get("sources", [])
            mode = rag_result.get("mode", "")
        except Exception:
            reply = ""
            sources = []
            mode = "error"

        # Scoring basé sur les mots-clés attendus
        reply_normalized = _normalize_text(reply)
        found = [kw for kw in keywords if _normalize_text(kw) in reply_normalized]
        missing = [kw for kw in keywords if _normalize_text(kw) not in reply_normalized]

        # Score = % de mots-clés trouvés + bonus si au moins 1 source citée
        kw_score = round((len(found) / len(keywords)) * 85) if keywords else 0
        source_bonus = 15 if sources else 0
        score = min(100, kw_score + source_bonus)

        # Pénalité si RAG indisponible
        if mode in ("rag_error", "error"):
            score = 0

        total_score += score
        categories_scores.setdefault(categorie, []).append(score)

        results.append({
            "id": q_id,
            "categorie": categorie,
            "question": question_text,
            "score": score,
            "keywords_found": found,
            "keywords_missing": missing,
            "sources_count": len(sources),
            "mode": mode,
            "reponse_extrait": reply[:200] + ("…" if len(reply) > 200 else ""),
        })

    # Score global
    score_global = round(total_score / len(questions)) if questions else 0

    # Score par catégorie
    scores_par_categorie = {
        cat: round(sum(scores) / len(scores))
        for cat, scores in categories_scores.items()
    }

    # Recommandations automatiques
    recommandations = []
    if score_global >= 80:
        recommandations.append("✅ Système RAG de bonne qualité. Prêt pour la production.")
    elif score_global >= 60:
        recommandations.append("⚠️ Qualité acceptable. Quelques documents sources à améliorer.")
    else:
        recommandations.append("❌ Qualité insuffisante. Vérifiez les documents source et les paramètres RAG (K_SEARCH, N_CONTEXT).")

    # Identifier les catégories faibles
    for cat, score in scores_par_categorie.items():
        if score < 50:
            recommandations.append(f"⚠️ Catégorie '{cat}' : score faible ({score}/100). Ajoutez des documents sur ce sujet.")

    # Identifier les questions en échec
    failed = [r for r in results if r["score"] < 40]
    if failed:
        ids = ", ".join(r["id"] for r in failed)
        recommandations.append(f"❌ Questions à revoir : {ids}")

    return {
        "score_global": score_global,
        "total_questions": len(questions),
        "scores_par_categorie": scores_par_categorie,
        "recommandations": recommandations,
        "questions": results,
        # Rappel : les questions ont été préparées dans le cadre de SA-57
        "source_questions": "rag_eval_questions.json (SA-57)",
    }


# ---------------------------------------------------------------------------
# ADMIN — Filières, Options, Documents RAG (SA-39 → SA-46)
# ---------------------------------------------------------------------------

from .models import Filiere, FiliereOption, RagDocument  # noqa: E402


def _sync_rag_index(
    doc_id: Optional[int] = None,
    operation: str = "create",
    document_name: Optional[str] = None,
) -> None:
    """
    SA-47 — Synchronisation automatique PostgreSQL ↔ ChromaDB (incrémentale).

    - operation='create' ou 'update' : indexe seulement le document concerné
    - operation='delete'             : supprime les vecteurs du document
    - operation='rebuild'            : rebuild complet (fallback)
    """
    logger = logging.getLogger(__name__)
    with SessionLocal() as db:
        try:
            # Marquer "en cours" si on connaît le doc
            if doc_id and operation != "delete":
                doc = db.get(RagDocument, doc_id)
                if doc:
                    doc.statut = "en cours"
                    db.commit()

            # ── Suppression des vecteurs (Lacune 3) ──
            if operation == "delete" and doc_id:
                result_remove = rag_remove_document(
                    doc_id, "fichier", document_name=document_name
                )
                rag_remove_document(doc_id, "texte")
                logger.info(
                    "SA-47: Vecteurs supprimés pour doc_id=%s — %s chunks retirés",
                    doc_id, result_remove.get("removed", 0)
                )
                return

            # ── Indexation incrémentale (Lacune 1 + 2) ──
            if doc_id and operation in ("create", "update"):
                doc = db.get(RagDocument, doc_id)
                if not doc:
                    logger.warning("SA-47: doc_id=%s introuvable", doc_id)
                    return

                if doc.doc_type == "texte" and doc.contenu:
                    # Lacune 2 — Indexer le texte libre directement
                    filiere = db.get(Filiere, doc.filiere_id) if doc.filiere_id else None
                    dept_key = department_for_document(
                        filiere_slug=filiere.slug if filiere else None
                    )

                    result = rag_index_text(
                        doc_id=doc.id,
                        titre=doc.titre,
                        contenu=doc.contenu,
                        categorie=doc.categorie or "",
                        dept_key=dept_key,
                        source_url=doc.source_url or "",
                    )

                elif doc.doc_type == "fichier" and doc.file_path:
                    # Lacune 1 — Indexer seulement ce fichier PDF
                    from pathlib import Path as _P
                    pdf_path = _P(doc.file_path)
                    if not pdf_path.exists():
                        # Essayer la reconstruction globale si fichier absent
                        result = rebuild_index()
                    else:
                        filiere = db.get(Filiere, doc.filiere_id) if doc.filiere_id else None
                        dept_key = department_for_document(
                            file_name=pdf_path.name,
                            filiere_slug=filiere.slug if filiere else None,
                        )

                        result = rag_index_document(
                            pdf_path=str(pdf_path),
                            dept_key=dept_key,
                            file_name=pdf_path.name,
                        )
                else:
                    # Fallback : rebuild global
                    result = rebuild_index()

                success = result.get("success", False)
                doc.statut = "indexé" if success else "erreur"
                db.commit()

                logger.info(
                    "SA-47: Sync incrémentale %s doc_id=%s — added=%s updated=%s success=%s",
                    doc.doc_type, doc_id,
                    result.get("added", "?"), result.get("updated", "?"), success
                )
                return

            # ── Fallback rebuild global ──
            result = rebuild_index()
            if doc_id:
                doc = db.get(RagDocument, doc_id)
                if doc:
                    doc.statut = "indexé" if result.get("success") else "erreur"
                    db.commit()
            logger.info("SA-47: Rebuild global — chunks=%s", result.get("chunks", "?"))

        except Exception as exc:
            logger.exception("SA-47: Erreur sync RAG doc_id=%s : %s", doc_id, exc)
            if doc_id:
                try:
                    doc = db.get(RagDocument, doc_id)
                    if doc:
                        doc.statut = "erreur"
                        db.commit()
                except Exception:
                    pass


def _filiere_out(f: Filiere, db: Session) -> dict:
    opt_count = db.query(FiliereOption.id).filter_by(filiere_id=f.id).count()
    doc_count = db.query(RagDocument.id).filter_by(filiere_id=f.id).count()
    return {
        "id": f.id, "slug": f.slug, "label": f.label,
        "etablissement": f.etablissement, "description": f.description,
        "niveau": f.niveau, "option_count": opt_count, "doc_count": doc_count,
        "created_at": f.created_at.isoformat() if f.created_at else None,
    }


def _option_out(o: FiliereOption) -> dict:
    return {
        "id": o.id, "filiere_id": o.filiere_id, "parent_id": o.parent_id,
        "kind": o.kind or "option", "slug": o.slug,
        "label": o.label, "description": o.description,
        "created_at": o.created_at.isoformat() if o.created_at else None,
    }


@app.get("/api/program-catalogue")
def program_catalogue(db: Session = Depends(get_db)):
    """Expose the admin-managed filière hierarchy to candidate navigation."""
    filieres = db.query(Filiere).order_by(Filiere.label).all()
    options = (
        db.query(FiliereOption)
        .order_by(FiliereOption.label)
        .all()
    )
    by_filiere: dict[int, list[FiliereOption]] = {}
    for option in options:
        by_filiere.setdefault(option.filiere_id, []).append(option)

    catalogue = []
    for filiere in filieres:
        filiere_options = by_filiere.get(filiere.id, [])
        orientations = [
            {
                **_option_out(orientation),
                "options": [
                    _option_out(option)
                    for option in filiere_options
                    if option.parent_id == orientation.id
                ],
            }
            for orientation in filiere_options
            if orientation.kind == "orientation" and orientation.parent_id is None
        ]
        catalogue.append({
            "id": filiere.id,
            "slug": filiere.slug,
            "label": filiere.label,
            "etablissement": filiere.etablissement,
            "niveau": filiere.niveau,
            "description": filiere.description,
            "orientations": orientations,
            "options": [
                _option_out(option)
                for option in filiere_options
                if option.kind != "orientation" and option.parent_id is None
            ],
        })
    return catalogue


def _doc_out(d: RagDocument) -> dict:
    from .database import SessionLocal
    filiere_slug = option_slug = None
    with SessionLocal() as s:
        if d.filiere_id:
            f = s.get(Filiere, d.filiere_id)
            filiere_slug = f.slug if f else None
        if d.option_id:
            o = s.get(FiliereOption, d.option_id)
            option_slug = o.slug if o else None
    return {
        "id": d.id, "filiere_id": d.filiere_id, "option_id": d.option_id,
        "titre": d.titre, "categorie": d.categorie, "source_url": d.source_url,
        "doc_type": d.doc_type, "statut": d.statut, "extrait": d.extrait,
        "filiere": filiere_slug, "option": option_slug,
        "date_ajout": d.created_at.date().isoformat() if d.created_at else None,
        "download_url": f"/api/admin/rag/documents/{d.id}/file" if d.file_path or d.file_content else None,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
    }


# ── Filières ────────────────────────────────────────────────────────────────

class FiliereIn(InputModel):
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[\w\-]+$")
    label: str = Field(min_length=2, max_length=200)
    etablissement: str = Field(default="IIT", pattern=r"^(IIT|ISB|ISA|2I2S)$")
    description: str = Field(default="", max_length=2000)
    niveau: str = Field(default="", max_length=80)


@app.get("/api/admin/filieres")
def list_filieres(u: User = Depends(staff), db: Session = Depends(get_db)):
    """Liste toutes les filières avec compteurs."""
    filieres = db.query(Filiere).order_by(Filiere.label).all()
    return [_filiere_out(f, db) for f in filieres]


@app.get("/api/admin/filieres/{filiere_id}")
def get_filiere(filiere_id: int, u: User = Depends(staff), db: Session = Depends(get_db)):
    f = db.get(Filiere, filiere_id)
    if not f:
        raise HTTPException(404, "Filière introuvable")
    return _filiere_out(f, db)


@app.post("/api/admin/filieres", status_code=201)
def create_filiere(v: FiliereIn, u: User = Depends(staff), db: Session = Depends(get_db)):
    """Crée une nouvelle filière."""
    if u.role not in ("admin", "direction"):
        raise HTTPException(403, "Réservé aux administrateurs")
    if db.query(Filiere).filter_by(slug=v.slug).first():
        raise HTTPException(409, "Une filière avec ce slug existe déjà")
    f = Filiere(**v.model_dump())
    db.add(f)
    db.commit()
    db.refresh(f)
    return _filiere_out(f, db)


@app.put("/api/admin/filieres/{filiere_id}")
def update_filiere(
    filiere_id: int, v: FiliereIn,
    u: User = Depends(staff), db: Session = Depends(get_db)
):
    """Met à jour une filière."""
    if u.role not in ("admin", "direction"):
        raise HTTPException(403, "Réservé aux administrateurs")
    f = db.get(Filiere, filiere_id)
    if not f:
        raise HTTPException(404, "Filière introuvable")
    # Si slug change, vérifier unicité
    if v.slug != f.slug and db.query(Filiere).filter_by(slug=v.slug).first():
        raise HTTPException(409, "Slug déjà utilisé")
    for field, value in v.model_dump().items():
        setattr(f, field, value)
    db.commit()
    return _filiere_out(f, db)


@app.delete("/api/admin/filieres/{filiere_ref}", status_code=204)
def delete_filiere(
    filiere_ref: str,
    cascade: bool = False,
    u: User = Depends(staff), db: Session = Depends(get_db)
):
    """Supprime une filière, par id numérique ou par slug."""
    if u.role not in ("admin", "direction"):
        raise HTTPException(403, "Réservé aux administrateurs")
    f = (
        db.get(Filiere, int(filiere_ref))
        if filiere_ref.isdigit()
        else db.query(Filiere).filter_by(slug=filiere_ref).first()
    )
    if not f:
        raise HTTPException(404, "Filière introuvable")
    opt_count = db.query(FiliereOption.id).filter_by(filiere_id=f.id).count()
    doc_count = db.query(RagDocument.id).filter_by(filiere_id=f.id).count()
    if (opt_count or doc_count) and not cascade:
        raise HTTPException(
            409,
            f"Cette filière contient {opt_count} option(s) et {doc_count} document(s). "
            "Utilisez ?cascade=true pour tout supprimer."
        )
    if cascade:
        documents = db.query(RagDocument).filter_by(filiere_id=f.id).all()
        for document in documents:
            path = _document_file_path(document)
            if path and path.is_file():
                path.unlink()
        db.query(RagDocument).filter_by(filiere_id=f.id).delete()
        db.query(FiliereOption).filter_by(filiere_id=f.id).delete()
    db.delete(f)
    db.commit()


# ── Options ─────────────────────────────────────────────────────────────────

class OptionIn(InputModel):
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[\w\-]+$")
    label: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    kind: Optional[Literal["orientation", "option"]] = None
    parent_id: Optional[int] = None


def _validate_option_parent(
    db: Session, filiere_id: int, kind: str, parent_id: Optional[int]
) -> None:
    if kind == "orientation" and parent_id is not None:
        raise HTTPException(422, "Une orientation doit être directement rattachée à une filière")
    if parent_id is None:
        return
    parent = db.get(FiliereOption, parent_id)
    if not parent or parent.filiere_id != filiere_id or parent.kind != "orientation":
        raise HTTPException(422, "Une option doit être rattachée à une orientation de la même filière")


@app.get("/api/admin/filieres/{filiere_id}/options")
def list_options(
    filiere_id: int, u: User = Depends(staff), db: Session = Depends(get_db)
):
    """Liste les options d'une filière."""
    if not db.get(Filiere, filiere_id):
        raise HTTPException(404, "Filière introuvable")
    opts = db.query(FiliereOption).filter_by(filiere_id=filiere_id).order_by(FiliereOption.label).all()
    return [_option_out(o) for o in opts]


@app.post("/api/admin/filieres/{filiere_id}/options", status_code=201)
def create_option(
    filiere_id: int, v: OptionIn,
    u: User = Depends(staff), db: Session = Depends(get_db)
):
    """Ajoute une orientation ou une option à une filière."""
    if not db.get(Filiere, filiere_id):
        raise HTTPException(404, "Filière introuvable")
    if db.query(FiliereOption).filter_by(filiere_id=filiere_id, slug=v.slug).first():
        raise HTTPException(409, "Une orientation ou option avec ce slug existe déjà dans cette filière")
    payload = v.model_dump(exclude={"kind", "parent_id"})
    kind = v.kind or "option"
    _validate_option_parent(db, filiere_id, kind, v.parent_id)
    o = FiliereOption(
        filiere_id=filiere_id,
        kind=kind,
        parent_id=v.parent_id,
        **payload,
    )
    db.add(o)
    db.commit()
    db.refresh(o)
    return _option_out(o)


@app.put("/api/admin/options/{option_id}")
def update_option(
    option_id: int, v: OptionIn,
    u: User = Depends(staff), db: Session = Depends(get_db)
):
    """Met à jour une option."""
    o = db.get(FiliereOption, option_id)
    if not o:
        raise HTTPException(404, "Option introuvable")
    payload = v.model_dump(exclude_unset=True)
    kind = payload.get("kind") or o.kind or "option"
    parent_id = payload.get("parent_id", o.parent_id)
    _validate_option_parent(db, o.filiere_id, kind, parent_id)
    if kind != "orientation" and db.query(FiliereOption.id).filter_by(parent_id=o.id).count():
        raise HTTPException(409, "Une orientation contenant des options ne peut pas devenir une option")
    if "kind" in payload:
        payload["kind"] = kind
    for field, value in payload.items():
        setattr(o, field, value)
    db.commit()
    return _option_out(o)


@app.delete("/api/admin/options/{option_id}", status_code=204)
def delete_option(
    option_id: int, u: User = Depends(staff), db: Session = Depends(get_db)
):
    """Supprime une option."""
    o = db.get(FiliereOption, option_id)
    if not o:
        raise HTTPException(404, "Option introuvable")
    to_delete = [o]
    pending = [o.id]
    while pending:
        child_ids = [
            row[0]
            for row in db.query(FiliereOption.id)
            .filter(FiliereOption.parent_id.in_(pending))
            .all()
        ]
        if not child_ids:
            break
        pending = child_ids
        to_delete.extend(db.query(FiliereOption).filter(FiliereOption.id.in_(child_ids)).all())
    delete_ids = [item.id for item in to_delete]
    db.query(RagDocument).filter(RagDocument.option_id.in_(delete_ids)).update(
        {"option_id": None}, synchronize_session=False
    )
    for item in reversed(to_delete):
        db.delete(item)
    db.commit()


# ── Documents RAG ────────────────────────────────────────────────────────────


def _store_uploaded_file(
    filename: str, content: bytes, filiere_slug: str, doc_title: Optional[str] = None
) -> tuple[str, Path, bytes]:
    suffix = Path(filename).suffix.lower()
    if suffix not in (".pdf", ".docx", ".txt"):
        raise HTTPException(422, "Formats acceptés : PDF, DOCX, TXT")
    if suffix == ".pdf" and b"%PDF-" not in content[:1024]:
        raise HTTPException(422, "Le fichier ne semble pas être un PDF valide")
    stem = re.sub(r"[^\w-]", "_", Path(filename).stem).strip("._")[:160] or "document"
    folder = RAG_DOCS_ROOT / filiere_slug
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{stem}-{uuid4().hex[:12]}.pdf"

    # Keep a numeric prefix so agentic_rag.list_documents can recognize the PDF.
    if not re.match(r"^\d+_", target.name):
        raise HTTPException(
            422,
            "Nom de fichier incompatible avec le RAG : le nom doit commencer par "
            "un préfixe numérique suivi de `_` (ex. `12_ISB_Marketing.pdf`) "
            "pour que agentic_rag indexe le document.",
        )

    try:
        from .converter_iit import convert_and_standardize_file
        final_content = convert_and_standardize_file(
            filename=filename,
            content=content,
            target_pdf_path=target,
            doc_title=doc_title,
        )
    except Exception as e:
        # Plus de repli silencieux vers l'original NON converti : on ne stocke
        # jamais un PDF qu'agentic_rag ne saura pas découper.
        if target.exists():
            target.unlink(missing_ok=True)
        raise HTTPException(422, f"Erreur lors de la conversion du document au format standard IIT : {e}")

    return str(target.relative_to(DATA_DIR)), target, final_content


def _document_file_path(doc: RagDocument) -> Optional[Path]:
    if not doc.file_path:
        return None
    stored = Path(doc.file_path)
    candidate = stored if stored.is_absolute() else DATA_DIR / stored
    try:
        candidate.resolve().relative_to(DATA_DIR.resolve())
    except ValueError:
        raise HTTPException(404, "Fichier introuvable")
    return candidate


def _restore_missing_rag_documents(db: Session) -> int:
    """Restore missing RAG files from their PostgreSQL binary copies."""
    restored = 0
    documents = (
        db.query(RagDocument)
        .filter(
            RagDocument.doc_type == "fichier",
            RagDocument.file_path.isnot(None),
            RagDocument.file_content.isnot(None),
        )
        .yield_per(100)
    )
    for document in documents:
        path = _document_file_path(document)
        if path is None or path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(document.file_content)
        restored += 1
    if restored:
        logging.getLogger(__name__).info(
            "Restored %s missing RAG document file(s) from PostgreSQL", restored
        )
    return restored


@app.get("/api/admin/rag/documents")
def list_admin_rag_documents(
    filiere_id: Optional[int] = None,
    option_id: Optional[int] = None,
    categorie: Optional[str] = None,
    q: Optional[str] = None,
    u: User = Depends(staff),
    db: Session = Depends(get_db),
):
    """Liste les documents RAG avec filtres optionnels."""
    query = db.query(RagDocument)
    if filiere_id:
        query = query.filter(RagDocument.filiere_id == filiere_id)
    if option_id:
        query = query.filter(RagDocument.option_id == option_id)
    if categorie:
        query = query.filter(RagDocument.categorie == categorie)
    if q:
        query = query.filter(RagDocument.titre.ilike(f"%{q}%"))
    docs = query.order_by(RagDocument.created_at.desc()).all()
    return [_doc_out(d) for d in docs]


@app.get("/api/admin/rag/documents/{doc_id}")
def get_rag_document(doc_id: int, u: User = Depends(staff), db: Session = Depends(get_db)):
    doc = db.get(RagDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable")
    return _doc_out(doc)


@app.get("/api/admin/rag/documents/{doc_id}/file")
def download_rag_document(doc_id: int, u: User = Depends(staff), db: Session = Depends(get_db)):
    doc = db.get(RagDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable")
    filename = Path(doc.extrait or f"{doc.titre}.pdf").name
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    path = _document_file_path(doc)
    if path and path.is_file():
        return FileResponse(path, media_type=media_type, filename=filename)
    if doc.file_content:
        return Response(
            content=doc.file_content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    raise HTTPException(404, "Fichier PDF introuvable")


@app.post("/api/admin/rag/documents", status_code=201)
async def create_rag_document(
    background_tasks: BackgroundTasks,
    titre: str = Form(...),
    categorie: str = Form(default=""),
    source_url: str = Form(default=""),
    filiere_id: Optional[int] = Form(default=None),
    option_id: Optional[int] = Form(default=None),
    contenu: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    u: User = Depends(staff),
    db: Session = Depends(get_db),
):
    """Crée un document RAG (fichier ou texte libre) et déclenche la sync vectorielle (SA-47)."""
    if u.role not in ("admin", "direction", "academic_iit", "academic_isb"):
        raise HTTPException(403, "Non autorisé")

    doc_type = "fichier" if file else "texte"
    file_path_str = None
    stored_path = None
    file_content = None
    extrait = ""
    filiere = db.get(Filiere, filiere_id) if filiere_id else None

    if filiere_id and filiere is None:
        raise HTTPException(404, "Filière introuvable")
    if option_id:
        option = db.get(FiliereOption, option_id)
        if not option or not filiere or option.filiere_id != filiere.id:
            raise HTTPException(422, "L'option ne correspond pas à la filière sélectionnée")

    if file:
        if not filiere:
            raise HTTPException(422, "La filière est obligatoire pour un fichier")
        content = await file.read()
        if not content:
            raise HTTPException(422, "Le fichier est vide")
        if len(content) > 50 * 1024 * 1024:
            raise HTTPException(413, "Fichier trop volumineux (50 MB max)")
        file_path_str, stored_path, file_content = _store_uploaded_file(
            file.filename or "document.pdf", content, filiere.slug, doc_title=titre
        )
        extrait = Path(file_path_str).name
        if not titre.strip():
            titre = Path(file.filename or "document.pdf").stem
    elif contenu:
        extrait = contenu[:200]
    else:
        raise HTTPException(422, "Fournir un fichier ou un contenu texte")

    doc = RagDocument(
        filiere_id=filiere_id, option_id=option_id,
        titre=titre, categorie=categorie, source_url=source_url,
        doc_type=doc_type, file_path=file_path_str, file_content=file_content,
        contenu=contenu, extrait=extrait, statut="pending",
    )
    try:
        db.add(doc)
        db.commit()
        db.refresh(doc)
    except Exception:
        db.rollback()
        if stored_path and stored_path.exists():
            stored_path.unlink()
        raise

    # SA-47 — Synchronisation automatique PostgreSQL ↔ ChromaDB en arrière-plan
    background_tasks.add_task(_sync_rag_index, doc.id, "create")

    return _doc_out(doc)


@app.put("/api/admin/rag/documents/{doc_id}")
async def update_rag_document(
    doc_id: int,
    background_tasks: BackgroundTasks,
    titre: str = Form(..., min_length=1, max_length=300),
    categorie: str = Form(default="", max_length=80),
    source_url: str = Form(default="", max_length=500),
    filiere_id: Optional[int] = Form(default=None),
    option_id: Optional[int] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    u: User = Depends(staff), db: Session = Depends(get_db)
):
    """Met à jour les métadonnées et, si fourni, le fichier d'un document RAG (SA-47)."""
    doc = db.get(RagDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable")
    titre = titre.strip()
    if not titre:
        raise HTTPException(422, "Le titre est requis")
    if filiere_id is not None and not db.get(Filiere, filiere_id):
        raise HTTPException(404, "Filière introuvable")
    if option_id is not None:
        option = db.get(FiliereOption, option_id)
        if not option:
            raise HTTPException(404, "Option introuvable")
        if filiere_id is None or option.filiere_id != filiere_id:
            raise HTTPException(422, "L'option doit appartenir à la filière sélectionnée")

    doc.titre = titre
    doc.categorie = categorie
    doc.source_url = source_url
    doc.filiere_id = filiere_id
    doc.option_id = option_id

    old_path = None
    stored_path = None
    if file:
        filiere = db.get(Filiere, filiere_id) if filiere_id else None
        if not filiere:
            raise HTTPException(422, "La filière est obligatoire pour remplacer le fichier")
        content = await file.read()
        if not content:
            raise HTTPException(422, "Le fichier est vide")
        if len(content) > 50 * 1024 * 1024:
            raise HTTPException(413, "Fichier trop volumineux (50 MB max)")
        old_path = _document_file_path(doc)
        file_path_str, stored_path, file_content = _store_uploaded_file(
            file.filename or "document.pdf", content, filiere.slug, doc_title=titre
        )
        doc.file_path = file_path_str
        doc.file_content = file_content
        doc.contenu = None
        doc.doc_type = "fichier"
        doc.extrait = Path(file_path_str).name
        doc.statut = "pending"

    try:
        db.commit()
    except Exception:
        db.rollback()
        if stored_path and stored_path.exists():
            stored_path.unlink()
        raise

    if old_path and old_path != stored_path and old_path.is_file():
        try:
            old_path.unlink()
        except OSError:
            logging.getLogger(__name__).exception(
                "Unable to remove replaced RAG document file %s", old_path
            )

    # SA-47 — Sync auto si le fichier a changé
    if file:
        background_tasks.add_task(_sync_rag_index, doc.id, "update")

    return _doc_out(doc)


@app.delete("/api/admin/rag/documents/{doc_id}", status_code=204)
def delete_rag_document(
    doc_id: int,
    background_tasks: BackgroundTasks,
    u: User = Depends(staff), db: Session = Depends(get_db)
):
    """Supprime un document RAG, son fichier et le retire de ChromaDB (SA-47)."""
    if u.role not in ("admin", "direction", "academic_iit", "academic_isb"):
        raise HTTPException(403, "Non autorisé")
    doc = db.get(RagDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable")
    path = _document_file_path(doc)
    if path and path.is_file():
        path.unlink()
    document_name = Path(doc.file_path).name if doc.doc_type == "fichier" and doc.file_path else None
    db.delete(doc)
    db.commit()
    # SA-47 — Rebuild pour retirer les vecteurs du document supprimé
    background_tasks.add_task(_sync_rag_index, doc_id, "delete", document_name)


@app.post("/api/admin/rag/documents/{doc_id}/reindex")
def reindex_document(
    doc_id: int, u: User = Depends(staff), db: Session = Depends(get_db)
):
    """Marque un document pour réindexation et reconstruit l'index RAG global."""
    if u.role not in ("admin", "direction"):
        raise HTTPException(403, "Réservé aux administrateurs")
    doc = db.get(RagDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable")
    doc.statut = "en cours"
    db.commit()
    result = rebuild_index()
    doc.statut = "indexé" if result.get("success") else "erreur"
    db.commit()
    return {"message": f"Document '{doc.titre}' réindexé.", "statut": doc.statut}


# ── Statistiques admin ───────────────────────────────────────────────────────

@app.get("/api/admin/stats")
def admin_stats(u: User = Depends(staff), db: Session = Depends(get_db)):
    """Statistiques globales pour le dashboard admin."""
    return {
        "filieres": db.query(Filiere).count(),
        "options": db.query(FiliereOption).count(),
        "documents": db.query(RagDocument).count(),
        "documents_par_filiere": [
            {
                "filiere": f.label,
                "count": db.query(RagDocument).filter_by(filiere_id=f.id).count()
            }
            for f in db.query(Filiere).all()
        ],
        "statuts": {
            s: db.query(RagDocument).filter_by(statut=s).count()
            for s in ("pending", "indexé", "en cours", "erreur")
        }
    }


# ── Documents RAG par slug (contrat du frontend admin) ───────────────────────


def _filiere_by_slug(db: Session, slug: str) -> Filiere:
    f = db.query(Filiere).filter_by(slug=slug).first()
    if not f:
        raise HTTPException(404, "Filière introuvable")
    return f


@app.get("/api/admin/filieres/{slug}/docs")
def filiere_docs_by_slug(
    slug: str, u: User = Depends(staff), db: Session = Depends(get_db)
):
    f = _filiere_by_slug(db, slug)
    docs = (
        db.query(RagDocument)
        .filter_by(filiere_id=f.id)
        .order_by(RagDocument.created_at.desc())
        .all()
    )
    return [_doc_out(d) for d in docs]


@app.post("/api/admin/filieres/{slug}/docs", status_code=201)
async def upload_filiere_doc(
    slug: str,
    file: UploadFile = File(...),
    option_id: Optional[int] = Form(default=None),
    u: User = Depends(staff), db: Session = Depends(get_db),
):
    if u.role not in ("admin", "direction", "academic_iit", "academic_isb"):
        raise HTTPException(403, "Non autorisé")
    f = _filiere_by_slug(db, slug)
    fname = file.filename or "document.pdf"
    if not fname.lower().endswith((".pdf", ".docx", ".txt")):
        raise HTTPException(422, "Formats acceptés : PDF, DOCX, TXT")
    content = await file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(413, "Fichier trop volumineux (50 MB max)")
    if option_id:
        option = db.get(FiliereOption, option_id)
        if not option or option.filiere_id != f.id:
            raise HTTPException(422, "L'option ne correspond pas à cette filière")
    stored_path = None
    file_path, stored_path, file_content = _store_uploaded_file(fname, content, f.slug)
    doc = RagDocument(
        filiere_id=f.id, option_id=option_id, titre=Path(fname).stem,
        doc_type="fichier", file_path=file_path, file_content=file_content,
        extrait=Path(file_path).name, statut="pending",
    )
    try:
        db.add(doc)
        db.commit()
        db.refresh(doc)
    except Exception:
        db.rollback()
        if stored_path.exists():
            stored_path.unlink()
        raise
    return _doc_out(doc)


@app.delete("/api/admin/filieres/{slug}/docs/{filename}", status_code=204)
def delete_filiere_doc(
    slug: str, filename: str,
    u: User = Depends(staff), db: Session = Depends(get_db),
):
    if u.role not in ("admin", "direction", "academic_iit", "academic_isb"):
        raise HTTPException(403, "Non autorisé")
    f = _filiere_by_slug(db, slug)
    doc = (
        db.query(RagDocument)
        .filter_by(filiere_id=f.id, extrait=filename)
        .first()
    )
    if not doc:
        raise HTTPException(404, "Document introuvable")
    path = _document_file_path(doc)
    if path and path.is_file():
        path.unlink()
    db.delete(doc)
    db.commit()


@app.post("/api/admin/filieres/{slug}/rebuild")
def rebuild_filiere_by_slug(
    slug: str, u: User = Depends(staff), db: Session = Depends(get_db)
):
    if u.role not in ("admin", "direction"):
        raise HTTPException(403, "Réservé aux administrateurs")
    _filiere_by_slug(db, slug)
    result = rebuild_index()
    return {"message": "Index RAG reconstruit", **result}


# ---------------------------------------------------------------------------
# SA-25 / SA-26 / SA-29 — Sessions visiteurs sans compte
# ---------------------------------------------------------------------------
