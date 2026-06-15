"""Embedding 配置表 — 用户级向量模型配置

Revision ID: 006_embedding_configs
Revises: 005_agent_logs
Create Date: 2026-06-13
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "006_embedding_configs"
down_revision: Union[str, None] = "005_agent_logs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "embedding_configs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model_name", sa.String(128), nullable=False),
        sa.Column("api_key", sa.Text(), nullable=True),
        sa.Column("base_url", sa.String(256), nullable=True),
        sa.Column("dimensions", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="false"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "name", name="uq_embedding_config_user_name"),
    )
    op.create_index("ix_embedding_configs_user_id", "embedding_configs", ["user_id"])
    op.create_index("ix_embedding_configs_is_active", "embedding_configs", ["is_active"])


def downgrade() -> None:
    op.drop_index("ix_embedding_configs_is_active", table_name="embedding_configs")
    op.drop_index("ix_embedding_configs_user_id", table_name="embedding_configs")
    op.drop_table("embedding_configs")
