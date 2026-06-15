"""项目历史持久化 — 添加 trace/统计/归档字段

Revision ID: 004_project_history
Revises: 003_project_persistence
Create Date: 2026-06-12
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "004_project_history"
down_revision: Union[str, None] = "003_project_persistence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("project_memory", sa.Column("requirement_full", sa.Text(), nullable=True))
    op.add_column("project_memory", sa.Column("execution_strategy", sa.JSON(), server_default="{}"))
    op.add_column("project_memory", sa.Column("agent_trace", sa.JSON(), server_default="[]"))
    op.add_column("project_memory", sa.Column("total_tokens", sa.Integer(), server_default="0"))
    op.add_column("project_memory", sa.Column("total_llm_calls", sa.Integer(), server_default="0"))
    op.add_column("project_memory", sa.Column("review_rounds", sa.Integer(), server_default="0"))
    op.add_column("project_memory", sa.Column("completed_at", sa.DateTime(), nullable=True))
    op.add_column("project_memory", sa.Column("tags", sa.JSON(), server_default="[]"))
    op.add_column("project_memory", sa.Column("is_archived", sa.Boolean(), server_default="false"))
    op.create_index("ix_project_memory_is_archived", "project_memory", ["is_archived"])


def downgrade() -> None:
    op.drop_index("ix_project_memory_is_archived", table_name="project_memory")
    op.drop_column("project_memory", "is_archived")
    op.drop_column("project_memory", "tags")
    op.drop_column("project_memory", "completed_at")
    op.drop_column("project_memory", "review_rounds")
    op.drop_column("project_memory", "total_llm_calls")
    op.drop_column("project_memory", "total_tokens")
    op.drop_column("project_memory", "agent_trace")
    op.drop_column("project_memory", "execution_strategy")
    op.drop_column("project_memory", "requirement_full")
