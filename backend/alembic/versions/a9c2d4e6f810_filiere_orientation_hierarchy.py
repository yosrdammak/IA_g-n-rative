"""Add orientation and nested option support.

Revision ID: a9c2d4e6f810
Revises: f3a5b7c9d1e3
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a9c2d4e6f810"
down_revision: Union[str, None] = "f3a5b7c9d1e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("filiere_options") as batch_op:
        batch_op.add_column(
            sa.Column("parent_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("kind", sa.String(length=20), server_default="option", nullable=False)
        )
        batch_op.create_foreign_key(
            "fk_filiere_options_parent_id",
            "filiere_options",
            ["parent_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index("ix_filiere_options_parent_id", ["parent_id"])


def downgrade() -> None:
    with op.batch_alter_table("filiere_options") as batch_op:
        batch_op.drop_index("ix_filiere_options_parent_id")
        batch_op.drop_constraint("fk_filiere_options_parent_id", type_="foreignkey")
        batch_op.drop_column("kind")
        batch_op.drop_column("parent_id")
