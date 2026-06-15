"""项目持久化增强 — 添加 user_id, file_count, output_path, status

Revision ID: 003_project_persistence
Revises: 002_model_configs
Create Date: 2026-06-12
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "003_project_persistence"
down_revision: Union[str, None] = "002_model_configs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("project_memory", sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("project_memory", sa.Column("file_count", sa.Integer(), server_default="0"))
    op.add_column("project_memory", sa.Column("output_path", sa.String(512), nullable=True))
    op.add_column("project_memory", sa.Column("status", sa.String(32), server_default="pending"))
    op.create_index("ix_project_memory_user_id", "project_memory", ["user_id"])
    op.create_index("ix_project_memory_status", "project_memory", ["status"])


def downgrade() -> None:
    op.drop_index("ix_project_memory_status", table_name="project_memory")
    op.drop_index("ix_project_memory_user_id", table_name="project_memory")
    op.drop_column("project_memory", "status")
    op.drop_column("project_memory", "output_path")
    op.drop_column("project_memory", "file_count")
    op.drop_column("project_memory", "user_id")
