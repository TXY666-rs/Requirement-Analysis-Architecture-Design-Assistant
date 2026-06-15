"""初始表结构 — project_memory / users / audit_log / task_queue

Revision ID: 001_initial
Revises:
Create Date: 2026-06-12
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 项目记忆表
    op.create_table(
        "project_memory",
        sa.Column("project_id", sa.String(64), primary_key=True),
        sa.Column("project_name", sa.String(256), nullable=False),
        sa.Column("requirement_hash", sa.String(32)),
        sa.Column("requirement_summary", sa.Text),
        sa.Column("tech_stack", sa.JSON, server_default="{}"),
        sa.Column("architecture_pattern", sa.String(64)),
        sa.Column("success", sa.Boolean, server_default="false"),
        sa.Column("error_log", sa.JSON, server_default="[]"),
        sa.Column("code_patterns", sa.JSON, server_default="[]"),
        sa.Column("review_feedback", sa.JSON, server_default="[]"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("duration_seconds", sa.Float, server_default="0"),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_project_memory_hash", "project_memory", ["requirement_hash"])
    op.create_index("idx_project_memory_pattern", "project_memory", ["architecture_pattern"])
    op.create_index("idx_project_memory_created", "project_memory", [sa.text("created_at DESC")])

    # 用户表
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("username", sa.String(128), unique=True, nullable=False),
        sa.Column("email", sa.String(256), unique=True, nullable=False),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("role", sa.String(32), server_default="user"),
        sa.Column("preferences", sa.JSON, server_default="{}"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("last_login", sa.DateTime),
    )

    # 审计日志
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("resource", sa.String(256)),
        sa.Column("details", sa.JSON),
        sa.Column("ip_address", sa.String(45)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_audit_log_user", "audit_log", ["user_id"])
    op.create_index("idx_audit_log_created", "audit_log", [sa.text("created_at DESC")])

    # 任务队列
    op.create_table(
        "task_queue",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("project_id", sa.String(64)),
        sa.Column("task_type", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), server_default="pending"),
        sa.Column("priority", sa.Integer, server_default="0"),
        sa.Column("payload", sa.JSON),
        sa.Column("result", sa.JSON),
        sa.Column("error", sa.Text),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime),
        sa.Column("completed_at", sa.DateTime),
    )
    op.create_index("idx_task_queue_status", "task_queue", ["status", sa.text("priority DESC")])


def downgrade() -> None:
    op.drop_table("task_queue")
    op.drop_table("audit_log")
    op.drop_table("users")
    op.drop_table("project_memory")
