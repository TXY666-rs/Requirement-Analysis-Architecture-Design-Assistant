"""Agent 中间产出持久化表

Revision ID: 007_agent_outputs
Revises: 006_embedding_configs
Create Date: 2026-06-13
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "007_agent_outputs"
down_revision: Union[str, None] = "006_embedding_configs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_outputs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("project_id", sa.String(64), sa.ForeignKey("project_memory.project_id"), nullable=False),
        sa.Column("node", sa.String(64), nullable=False),
        sa.Column("output_type", sa.String(32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), server_default="success"),
        sa.Column("duration_ms", sa.Float(), server_default="0"),
        sa.Column("model_used", sa.String(64), nullable=True),
        sa.Column("tokens_used", sa.Integer(), server_default="0"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_outputs_project", "agent_outputs", ["project_id"])
    op.create_index("ix_agent_outputs_project_node", "agent_outputs", ["project_id", "node"])


def downgrade() -> None:
    op.drop_index("ix_agent_outputs_project_node", table_name="agent_outputs")
    op.drop_index("ix_agent_outputs_project", table_name="agent_outputs")
    op.drop_table("agent_outputs")
