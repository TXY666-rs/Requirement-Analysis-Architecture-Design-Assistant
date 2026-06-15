"""自定义模型配置 + Agent 路由表

Revision ID: 002_model_configs
Revises: 001_initial
Create Date: 2026-06-12
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002_model_configs"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 模型配置表
    op.create_table(
        "model_configs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False, server_default="openai"),
        sa.Column("base_url", sa.String(512), nullable=False),
        sa.Column("api_key", sa.String(512), nullable=False),
        sa.Column("model_name", sa.String(128), nullable=False),
        sa.Column("max_tokens", sa.Integer, server_default="8192"),
        sa.Column("temperature", sa.Numeric(3, 2), server_default="0.10"),
        sa.Column("is_default", sa.Boolean, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "name", name="uq_model_configs_user_name"),
    )
    op.create_index("idx_model_configs_user", "model_configs", ["user_id"])

    # Agent 模型路由表
    op.create_table(
        "agent_model_routing",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("agent_name", sa.String(64), nullable=False),
        sa.Column("model_config_id", sa.Integer, sa.ForeignKey("model_configs.id"), nullable=False),
        sa.Column("priority", sa.Integer, server_default="0"),
        sa.UniqueConstraint("user_id", "agent_name", "priority", name="uq_routing_user_agent_pri"),
    )
    op.create_index("idx_routing_user", "agent_model_routing", ["user_id"])


def downgrade() -> None:
    op.drop_table("agent_model_routing")
    op.drop_table("model_configs")
