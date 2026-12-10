"""Catalogue tool and response formatting for personalized orientation."""

import re

from sqlalchemy.orm import Session

from .config import ORIENTATION_MAX_RECOMMENDATIONS
from .models import Profile, Program
from .services import normalize, preferred_city, rank_by_compatibility


ORIENTATION_REQUEST = re.compile(
    r"\b(?:orient(?:e|ez)[ -]moi|recommand\w*|conseill\w*|recommend\w*|"
    r"my orientation|mon orientation|mon objectif|mon projet|"
    r"(?:mon|my) (?:profil\w*|budget|niveau)|"
    r"adapt\w*|correspond\w*|suitable|best fit|compatible|choisir|choose)\b"
)
PROGRAM_REQUEST = re.compile(
    r"\b(?:formation\w*|filiere\w*|program\w*|parcours|orientation|"
    r"licence\w*|prepa\w*|master\w*|ingenierie|ingenieur\w*|"
    r"cursus|course\w*|degree\w*|stud(?:y|ies))\b"
)


def is_orientation_request(message: str) -> bool:
    question = normalize(message)
    if question.strip(" ?!.") in {"orientation", "mon orientation", "mes recommandations", "my recommendations"}:
        return True
    if re.search(r"\b(?:orient(?:e|ez)[ -]moi|atteindre mon objectif)\b", question):
        return True
    return bool(PROGRAM_REQUEST.search(question) and ORIENTATION_REQUEST.search(question))


def consult_published_programs(db: Session, profile: Profile) -> dict:
    """Read published programmes and apply the saved candidate criteria."""
    missing = [
        label for label, present in (
            ("section du bac", bool(profile.bac_section)),
            ("moyenne du bac", profile.bac_average is not None),
            ("notes par matière", bool(profile.subject_grades)),
        ) if not present
    ]
    has_profile = len(missing) < 3 or any((
        profile.interests, profile.goals, profile.study_duration,
        preferred_city(profile),
        profile.learning_style, profile.max_budget is not None,
    ))
    programs = db.query(Program).filter_by(published=True).all()
    result = {"missing_profile_fields": missing, "recommendations": [], "excluded": []}
    if not programs:
        return {**result, "status": "catalogue_empty"}
    if not has_profile:
        return {**result, "status": "profile_required"}

    ranked = rank_by_compatibility(programs, profile)
    recommendations = [
        (program, match) for program, match in ranked if match["eligible"]
    ][:ORIENTATION_MAX_RECOMMENDATIONS]
    return {
        **result,
        "status": "ready" if recommendations else "no_match",
        "recommendations": recommendations,
        "excluded": [(program, match) for program, match in ranked if not match["eligible"]],
    }


def orientation_reply(result: dict, language: str) -> str:
    english = language == "en"
    messages = {
        "catalogue_empty": (
            "Aucune formation n’est publiée actuellement.",
            "There are currently no published programs.",
        ),
        "profile_required": (
            "Complétez Mon profil avec votre section, vos notes ou vos préférences pour obtenir des recommandations personnalisées.",
            "Add your academic background, grades or preferences in My profile to receive personalized recommendations.",
        ),
        "no_match": (
            "Aucune formation publiée ne satisfait vos critères actuels. Consultez Mon orientation pour voir les motifs et les critères à revoir.",
            "No published program meets your current criteria. Open My orientation to see the reasons and review your criteria.",
        ),
    }
    if result["status"] in messages:
        return messages[result["status"]][english]

    lines = [
        "Formations publiées compatibles avec votre profil :"
        if not english else "Published programs that fit your saved profile:"
    ]
    for program, match in result["recommendations"]:
        details = []
        if program.annual_tuition is not None:
            unit = "TND/year" if english else "DT/an"
            details.append(f"{program.annual_tuition:g} {unit}")
        if program.duration_years is not None:
            unit = "year" if english else "an"
            if program.duration_years != 1:
                unit += "s"
            details.append(f"{program.duration_years} {unit}")
        if program.city:
            details.append(program.city)
        if match["matching_keywords"]:
            label = "shared interests" if english else "affinités"
            details.append(f"{label} : {', '.join(match['matching_keywords'][:3])}")
        compatibility = f"{match['score']}% match" if english else f"{match['score']} % de compatibilité"
        lines.append(f"• {program.name} ({program.institution}) — {' · '.join([compatibility, *details])}")

    if result["missing_profile_fields"]:
        lines.append(
            "Complete your academic information to refine these suggestions."
            if english else "Complétez vos données scolaires pour affiner ces propositions."
        )
    lines.append(
        "Scores are indicative. The institution makes the admission decision."
        if english else "Les scores sont indicatifs. L’établissement décide de l’admission."
    )
    return "\n".join(lines)


def answer_orientation_request(db: Session, profile: Profile, message: str) -> dict | None:
    if not is_orientation_request(message):
        return None
    result = consult_published_programs(db, profile)
    return {
        "reply": orientation_reply(result, profile.preferred_language),
        "sources": [],
        "steps": ["consult_published_programs"],
        "mode": "orientation",
    }
