from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    Float,
    DateTime,
    ForeignKey,
    JSON,
    LargeBinary,
    UniqueConstraint,
)
from .database import Base


def now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(150), nullable=False)
    role = Column(String(35), default="candidate", nullable=False)
    created_at = Column(DateTime(timezone=True), default=now)


class Program(Base):
    __tablename__ = "programs"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    institution = Column(String(10), nullable=False)
    category = Column(String(80), nullable=False)
    description = Column(Text, default="")
    prerequisites = Column(Text, default="")
    outcomes = Column(Text, default="")
    published = Column(Boolean, default=False)
    # Selection criteria (empty/None = no constraint), see services.compatibility.
    accepted_bac_sections = Column(JSON, default=list)
    min_average = Column(Float, nullable=True)
    key_subjects = Column(JSON, default=list)
    # Constraints & characteristics (US-2.4)
    annual_tuition = Column(Float, nullable=True)  # Frais de scolarité annuels (DT)
    duration_years = Column(Integer, nullable=True)  # Durée d'études (années)
    city = Column(String(80), default="Sfax")  # Ville / campus
    learning_style = Column(String(40), default="mixte")  # "pratique", "theorique", "mixte"


class Profile(Base):
    __tablename__ = "profiles"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    academic_level = Column(String(120), default="")
    interests = Column(Text, default="")
    goals = Column(Text, default="")
    preferred_language = Column(String(30), default="fr")
    bac_section = Column(String(40), nullable=True)
    bac_year = Column(Integer, nullable=True)
    bac_average = Column(Float, nullable=True)
    # {"mathematiques": 15.5, ...} — keys from services.SUBJECTS, grades out of 20.
    subject_grades = Column(JSON, default=dict)
    # Constraints & candidate preferences
    max_budget = Column(Float, nullable=True)  # Budget annuel maximum (DT)
    study_duration = Column(Integer, nullable=True)  # Durée d'études souhaitée (années)
    city = Column(String(80), nullable=True)  # Campus / Ville de prédilection
    learning_style = Column(String(40), nullable=True)  # "pratique", "theorique", "mixte"
    optional_subject_name = Column(String(80), nullable=True)  # Nom de la langue / matière optionnelle


class Conversation(Base):
    __tablename__ = "conversations"
    id = Column(Integer, primary_key=True)
    # nullable=True : les visiteurs sans compte peuvent avoir une conversation (SA-25)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    # Jeton UUID identifiant la session anonyme du visiteur (SA-25)
    session_token = Column(String(64), nullable=True, index=True)
    # Expiration automatique des sessions visiteurs après 24 h (SA-26)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=now)


class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    sender = Column(String(15), nullable=False)
    text = Column(Text, nullable=False)
    generation_seconds = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), default=now)


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("user_id", "program_id", name="uq_application_user_program"),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    program_id = Column(Integer, ForeignKey("programs.id"), nullable=False)
    phone = Column(String(30), nullable=False)
    consent = Column(Boolean, nullable=False)
    status = Column(String(45), default="submitted")
    created_at = Column(DateTime(timezone=True), default=now)


class Quiz(Base):
    __tablename__ = "quizzes"
    id = Column(Integer, primary_key=True)
    application_id = Column(
        Integer, ForeignKey("applications.id"), unique=True, nullable=False
    )
    questions = Column(JSON, nullable=False)
    answers = Column(JSON, nullable=True)
    score = Column(Integer, nullable=True)


class Appointment(Base):
    __tablename__ = "appointments"
    id = Column(Integer, primary_key=True)
    application_id = Column(
        Integer, ForeignKey("applications.id"), unique=True, nullable=False
    )
    scheduled_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(35), default="requested")


# ---------------------------------------------------------------------------
# Filières, options et documents RAG (SA-39 → SA-46)
# ---------------------------------------------------------------------------

class Filiere(Base):
    __tablename__ = "filieres"
    id = Column(Integer, primary_key=True)
    slug = Column(String(80), unique=True, nullable=False, index=True)
    label = Column(String(200), nullable=False)
    etablissement = Column(String(10), nullable=False, default="IIT")  # IIT | ISB
    description = Column(Text, default="")
    niveau = Column(String(80), default="")       # Ingénierie, Prépa, Licence…
    created_at = Column(DateTime(timezone=True), default=now)


class FiliereOption(Base):
    __tablename__ = "filiere_options"
    id = Column(Integer, primary_key=True)
    filiere_id = Column(Integer, ForeignKey("filieres.id"), nullable=False)
    parent_id = Column(
        Integer,
        ForeignKey("filiere_options.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    kind = Column(String(20), nullable=False, default="option", server_default="option")
    slug = Column(String(80), nullable=False)
    label = Column(String(200), nullable=False)
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint("filiere_id", "slug", name="uq_option_filiere_slug"),
    )


class RagDocument(Base):
    __tablename__ = "rag_documents"
    id = Column(Integer, primary_key=True)
    filiere_id = Column(Integer, ForeignKey("filieres.id"), nullable=True)
    option_id = Column(Integer, ForeignKey("filiere_options.id"), nullable=True)
    titre = Column(String(300), nullable=False)
    categorie = Column(String(80), default="")
    source_url = Column(String(500), default="")
    # "fichier" | "texte"
    doc_type = Column(String(20), default="fichier")
    # chemin relatif vers le fichier dans data/filieres/ (si doc_type=fichier)
    file_path = Column(String(500), nullable=True)
    # copie binaire du PDF (conservée aussi sous data/filieres/)
    file_content = Column(LargeBinary, nullable=True)
    # contenu texte brut (si doc_type=texte)
    contenu = Column(Text, nullable=True)
    # statut d'indexation : "pending" | "indexé" | "en cours" | "erreur"
    statut = Column(String(20), default="pending")
    extrait = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=now)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)


