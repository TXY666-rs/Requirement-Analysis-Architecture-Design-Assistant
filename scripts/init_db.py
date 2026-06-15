"""初始化数据库 — Alembic 迁移"""
import sys
from pathlib import Path

# 项目根目录加入 sys.path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def run_alembic_migrations():
    """执行 Alembic 迁移"""
    from alembic.config import Config
    from alembic import command

    alembic_cfg = Config(str(ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(alembic_cfg, "head")
    print("数据库迁移完成")


if __name__ == "__main__":
    run_alembic_migrations()
