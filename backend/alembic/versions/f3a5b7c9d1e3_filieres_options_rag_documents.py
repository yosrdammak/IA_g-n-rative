"""filieres, filiere_options, rag_documents (SA-39 → SA-46)

Revision ID: f3a5b7c9d1e3
Revises: e2f4a6b8c0d2
Create Date: 2026-12-01 10:00:00.000000

Crée les tables pour la gestion des filières, options et documents RAG
administrables depuis l'interface admin.
"""

from typing import Sequence, Union
from alembic import op, context
import sqlalchemy as sa

revision: str = "f3a5b7c9d1e3"
down_revision: Union[str, None] = "e2f4a6b8c0d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tables() -> set:
    if context.is_offline_mode():
        return set()
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    existing = _tables()

    if "filieres" not in existing:
        op.create_table(
            "filieres",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("slug", sa.String(80), nullable=False, unique=True),
            sa.Column("label", sa.String(200), nullable=False),
            sa.Column("etablissement", sa.String(10), nullable=False, server_default="IIT"),
            sa.Column("description", sa.Text(), server_default=""),
            sa.Column("niveau", sa.String(80), server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_filieres_slug", "filieres", ["slug"])

    if "filiere_options" not in existing:
        op.create_table(
            "filiere_options",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("filiere_id", sa.Integer(), sa.ForeignKey("filieres.id"), nullable=False),
            sa.Column("slug", sa.String(80), nullable=False),
            sa.Column("label", sa.String(200), nullable=False),
            sa.Column("description", sa.Text(), server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("filiere_id", "slug", name="uq_option_filiere_slug"),
        )

    if "rag_documents" not in existing:
        op.create_table(
            "rag_documents",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("filiere_id", sa.Integer(), sa.ForeignKey("filieres.id"), nullable=True),
            sa.Column("option_id", sa.Integer(), sa.ForeignKey("filiere_options.id"), nullable=True),
            sa.Column("titre", sa.String(300), nullable=False),
            sa.Column("categorie", sa.String(80), server_default=""),
            sa.Column("source_url", sa.String(500), server_default=""),
            sa.Column("doc_type", sa.String(20), server_default="fichier"),
            sa.Column("file_path", sa.String(500), nullable=True),
            sa.Column("file_content", sa.LargeBinary(), nullable=True),
            sa.Column("contenu", sa.Text(), nullable=True),
            sa.Column("statut", sa.String(20), server_default="pending"),
            sa.Column("extrait", sa.Text(), server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
    else:
        bind = op.get_bind()
        columns = {c["name"] for c in sa.inspect(bind).get_columns("rag_documents")}
        if "file_content" not in columns:
            op.add_column("rag_documents", sa.Column("file_content", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_table("rag_documents")
    op.drop_table("filiere_options")
    op.drop_index("ix_filieres_slug", table_name="filieres")
    op.drop_table("filieres")
