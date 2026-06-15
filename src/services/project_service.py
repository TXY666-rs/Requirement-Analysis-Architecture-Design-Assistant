"""项目服务 — 项目 CRUD + 生成调度"""
import uuid
import json
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as aioredis

from src.repositories.project_repo import ProjectMemoryRepository
from src.repositories.audit_repo import AuditLogRepository
from src.schemas.project import GenerateRequest, GenerateResponse
from src.config import settings


class ProjectService:

    def __init__(self, session: AsyncSession, redis: aioredis.Redis):
        self.session = session
        self.redis = redis
        self.project_repo = ProjectMemoryRepository(session)
        self.audit_repo = AuditLogRepository(session)

    async def create_generation(
        self, req: GenerateRequest, user_id: int, ip: str = ""
    ) -> GenerateResponse:
        """创建生成任务，将初始状态存入 Redis"""
        project_id = str(uuid.uuid4())[:12]

        initial_state = {
            "project_id": project_id,
            "project_name": req.project_name,
            "user_requirement": req.requirement,
            "user_id": str(user_id),
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "messages": [],
            "chat_history": [{"role": "user", "content": req.requirement}],
            "requirements_spec": None,
            "architecture_doc": None,
            "documentation": None,
            "current_phase": "pending",
            "errors": [],
            "human_feedback": None,
            "human_approved": False,
            "tech_stack_hint": req.tech_stack or {},
            "agent_trace": [],
        }

        await self.redis.set(
            f"{settings.REDIS_KEY_PREFIX}project:{project_id}",
            json.dumps(initial_state, ensure_ascii=False),
            ex=3600,
        )

        # 创建数据库记录（status=pending）
        try:
            from src.models.project import ProjectMemory
            project = ProjectMemory(
                project_id=project_id,
                user_id=user_id,
                project_name=req.project_name,
                requirement_summary=req.requirement[:500],
                requirement_full=req.requirement,
                tech_stack=req.tech_stack or {},
                status="pending",
            )
            self.session.add(project)
            await self.session.commit()
        except Exception as e:
            import structlog
            structlog.get_logger().warning("创建项目记录失败", error=str(e))

        await self.audit_repo.log(
            user_id, "generate", "/api/v2/generate",
            details={"project_id": project_id, "project_name": req.project_name},
            ip=ip,
        )

        return GenerateResponse(
            project_id=project_id,
            status="queued",
            stream_url=f"/api/v2/generate/{project_id}/stream",
        )

    async def list_projects(self, user_id: int = None) -> list[dict]:
        """兼容旧接口的简单列表"""
        if user_id:
            projects, _ = await self.project_repo.list_paginated(user_id, limit=50)
        else:
            projects = await self.project_repo.list_recent(limit=50)
        return [self._project_to_dict(p) for p in projects]

    async def list_projects_paginated(
        self,
        user_id: int,
        page: int = 1,
        page_size: int = 20,
        status: str = None,
        search: str = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> dict:
        """分页查询用户项目"""
        offset = (page - 1) * page_size
        projects, total = await self.project_repo.list_paginated(
            user_id=user_id,
            limit=page_size,
            offset=offset,
            status=status,
            search=search,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return {
            "projects": [self._project_to_dict(p) for p in projects],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    async def get_project_trace(self, project_id: str, user_id: int) -> dict | None:
        """获取项目的 Agent 执行轨迹"""
        project = await self.project_repo.get_by_project_id(project_id)
        if not project or (project.user_id != user_id and user_id != 0):
            return None
        return {
            "project_id": project_id,
            "agent_trace": project.agent_trace or [],
            "execution_strategy": project.execution_strategy or {},
            "total_tokens": project.total_tokens or 0,
            "total_llm_calls": project.total_llm_calls or 0,
            "review_rounds": project.review_rounds or 0,
        }

    async def archive_project(self, project_id: str, user_id: int) -> bool:
        """归档（软删除）项目"""
        project = await self.project_repo.get_by_project_id(project_id)
        if not project or project.user_id != user_id:
            return False
        project.is_archived = True
        await self.session.commit()
        return True

    async def get_project_state(self, project_id: str) -> dict | None:
        """从 Redis 获取项目状态（运行中的项目）"""
        data = await self.redis.get(f"{settings.REDIS_KEY_PREFIX}project:{project_id}")
        if data:
            return json.loads(data)
        return None

    def _project_to_dict(self, p) -> dict:
        return {
            "project_id": p.project_id,
            "project_name": p.project_name,
            "requirement_summary": p.requirement_summary,
            "tech_stack": p.tech_stack or {},
            "file_count": p.file_count or 0,
            "status": p.status or ("completed" if p.success else "failed"),
            "success": p.success,
            "duration_seconds": p.duration_seconds or 0,
            "created_at": str(p.created_at) if p.created_at else None,
            "completed_at": str(p.completed_at) if p.completed_at else None,
            "tags": p.tags or [],
            "total_tokens": p.total_tokens or 0,
        }
