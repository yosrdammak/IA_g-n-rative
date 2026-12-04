import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.main import _validate_option_parent, program_catalogue
from app.models import Filiere, FiliereOption


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_program_catalogue_returns_orientation_and_nested_options(db):
    filiere = Filiere(
        slug="genie-informatique",
        label="Génie informatique",
        etablissement="IIT",
        niveau="Ingénierie",
    )
    db.add(filiere)
    db.flush()
    orientation = FiliereOption(
        filiere_id=filiere.id,
        slug="glid",
        label="GLID",
        kind="orientation",
    )
    direct_option = FiliereOption(
        filiere_id=filiere.id,
        slug="reseaux",
        label="Réseaux",
        kind="option",
    )
    db.add_all([orientation, direct_option])
    db.flush()
    nested_option = FiliereOption(
        filiere_id=filiere.id,
        parent_id=orientation.id,
        slug="ia",
        label="Intelligence artificielle",
        kind="option",
    )
    db.add(nested_option)
    db.flush()

    catalogue = program_catalogue(db)

    assert catalogue[0]["label"] == "Génie informatique"
    assert catalogue[0]["orientations"][0]["label"] == "GLID"
    assert catalogue[0]["orientations"][0]["options"][0]["label"] == "Intelligence artificielle"
    assert catalogue[0]["options"][0]["label"] == "Réseaux"


def test_nested_option_must_belong_to_an_orientation_in_the_same_filiere(db):
    filiere = Filiere(slug="genie-informatique", label="Génie informatique", etablissement="IIT")
    other_filiere = Filiere(slug="genie-civil", label="Génie civil", etablissement="IIT")
    db.add_all([filiere, other_filiere])
    db.flush()
    orientation = FiliereOption(
        filiere_id=filiere.id, slug="glid", label="GLID", kind="orientation"
    )
    option = FiliereOption(
        filiere_id=filiere.id, slug="ia", label="IA", kind="option"
    )
    db.add_all([orientation, option])
    db.flush()

    _validate_option_parent(db, filiere.id, "option", orientation.id)
    with pytest.raises(HTTPException) as error:
        _validate_option_parent(db, filiere.id, "option", option.id)
    assert error.value.status_code == 422

    with pytest.raises(HTTPException):
        _validate_option_parent(db, filiere.id, "orientation", orientation.id)
    with pytest.raises(HTTPException):
        _validate_option_parent(db, other_filiere.id, "option", orientation.id)
