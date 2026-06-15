"""Agent 日志表 — 持久化 Agent 执行日志

Revision ID: 005_agent_logs
Revises: 004_project_history
Create Date: 2026-06-13
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "005_agent_logs"
down_revision: Union[str, None] = "004_project_history"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("project_id", sa.String(64), sa.ForeignKey("project_memory.project_id"), nullable=False),
        sa.Column("node", sa.String(64), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("level", sa.String(16), server_default="info"),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), server_default="{}"),
        sa.Column("timestamp", sa.DateTime(), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_logs_project_id", "agent_logs", ["project_id"])
    op.create_index("ix_agent_logs_node", "agent_logs", ["node"])
    op.create_index("ix_agent_logs_timestamp", "agent_logs", ["timestamp"])


def downgrade() -> None:
    op.drop_index("ix_agent_logs_timestamp", table_name="agent_logs")
    op.drop_index("ix_agent_logs_node", table_name="agent_logs")
    op.drop_index("ix_agent_logs_project_id", table_name="agent_logs")
    op.drop_table("agent_logs")
