"""Сведения о проверке записи, вид задачи и неповторимые номера проектов

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    kind = sa.Enum("check", "analysis", name="jobkind", native_enum=False, length=32)
    op.add_column("analysis_jobs", sa.Column("kind", kind, nullable=False, server_default="analysis"))
    op.add_column("source_videos", sa.Column("container", sa.String(16), nullable=False, server_default=""))
    op.add_column(
        "source_videos", sa.Column("interrupted", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("source_videos", sa.Column("damage", sa.JSON(), nullable=False, server_default="[]"))
    _recreate_projects(unique_numbers=True)


def downgrade() -> None:
    _recreate_projects(unique_numbers=False)
    for name in ("damage", "interrupted", "container"):
        op.drop_column("source_videos", name)
    op.drop_column("analysis_jobs", "kind")


def _recreate_projects(*, unique_numbers: bool) -> None:
    options = {"sqlite_autoincrement": unique_numbers}
    with op.batch_alter_table("projects", recreate="always", table_kwargs=options):
        pass
