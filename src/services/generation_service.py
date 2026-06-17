"""生成服务 — LangGraph 对话式编排 + SSE 事件流"""
import asyncio
import json
from datetime import datetime

import redis.asyncio as aioredis
import structlog

from src.config import settings
from src.core.event_bus import event_bus

logger = structlog.get_logger()


class GenerationService:

    def __init__(self, redis: aioredis.Redis):
        self.redis = redis
        # ★ B3 修复：持有 asyncio.Task 的强引用，避免被 GC 回收导致后台任务静默消失。
        # 同时用作重入保护：同一 project 的旧任务存在时取消旧任务，避免并发跑同一 graph。
        # key = project_id, value = (task, kind)  kind ∈ {"run", "resume"}
        self._background_tasks: dict[str, asyncio.Task] = {}

    def _track_task(self, project_id: str, coro, kind: str = "run") -> asyncio.Task:
        """统一创建后台任务并持有强引用；同一 project 的旧任务会被取消（防竞态）。"""
        # 取消同 project 的旧任务（B13 修复：连点 send_message 不再双写）
        old = self._background_tasks.get(project_id)
        if old and not old.done():
            logger.warning("取消同 project 旧后台任务以避免竞态", project_id=project_id)
            old.cancel()
        task = asyncio.create_task(coro)
        self._background_tasks[project_id] = task

        def _cleanup(_t: asyncio.Task):
            # 任务结束后从字典移除，避免内存无限增长
            if self._background_tasks.get(project_id) is _t:
                self._background_tasks.pop(project_id, None)

        task.add_done_callback(_cleanup)
        return task

    async def start_generation(self, project_id: str, user_id: int = 0):
        """后台启动 LangGraph 图执行"""
        state_data = await self.redis.get(f"{settings.REDIS_KEY_PREFIX}project:{project_id}")
        if not state_data:
            raise ValueError(f"Project {project_id} not found")

        initial_state = json.loads(state_data)
        self._track_task(
            project_id,
            self._run_graph_background(project_id, initial_state, user_id=user_id),
            kind="run",
        )

    async def send_message(self, project_id: str, message: str, user_id: int = 0):
        """发送用户消息，恢复对话（兼容 state 丢失的情况）

        ★ 重构：confirmed_phases 推进逻辑已迁移到 graph.py 的 update_confirmed_phases 节点
        （save_artifact 工具调用后由路由函数自动触发）。这里只做最朴素的 state 追加。
        """
        from src.core.graph import graph

        config = {"configurable": {"thread_id": project_id}}

        # 获取当前状态
        current_state = await graph.aget_state(config)

        if current_state and current_state.values:
            # state 在内存中 — 正常追加消息并恢复
            chat_history = list(current_state.values.get("chat_history", []))
            chat_history.append({"role": "user", "content": message})

            # ★ 同时更新 messages（保留 tool_calls + ToolMessage 上下文）
            # _build_messages 优先读 messages，所以必须同步追加用户回复
            messages = list(current_state.values.get("messages", []))
            messages.append({"role": "user", "content": message})

            await graph.aupdate_state(config, {
                "chat_history": chat_history,
                "messages": messages,
                "human_feedback": message,
                "current_phase": "user_message",
            })
            self._track_task(
                project_id,
                self._resume_graph_background(project_id, config),
                kind="resume",
            )
        else:
            # state 不在内存（服务重启 / 任务已结束）— 从磁盘加载历史重建 state
            await self._restart_with_history(project_id, message, user_id)

    async def _restart_with_history(self, project_id: str, new_message: str, user_id: int = 0):
        """从磁盘历史重建 state 并重新启动 graph

        ★ 修复：重建 state 时不仅恢复 chat_history，还要恢复：
        - artifacts（requirements/architecture/final_prompt）
        - confirmed_phases
        - uploaded_docs
        否则 LLM 会"忘记"已经确认过的阶段，重新问。
        """
        import json as json_lib
        from pathlib import Path

        # 默认值
        chat_history = []
        project_name = project_id
        artifacts = {}
        confirmed_phases = []
        uploaded_docs = []

        meta_path = Path(settings.OUTPUT_DIR) / project_id / "project.json"
        if meta_path.exists():
            try:
                meta = json_lib.loads(meta_path.read_text(encoding="utf-8"))
                chat_history = list(meta.get("chat_history", []))
                project_name = meta.get("project_name", project_id)
                # ★ 从 project.json 恢复 artifacts + confirmed_phases + uploaded_docs
                artifacts = dict(meta.get("artifacts", {}) or {})
                # confirmed_phases 历史上没存过 project.json，兜底用 artifacts 推断
                confirmed_phases = list(meta.get("confirmed_phases", []) or [])
                if not confirmed_phases:
                    # 推断规则：artifact 存在 = 该阶段已被用户确认过
                    if artifacts.get("requirements"):
                        confirmed_phases.append("requirements")
                    if artifacts.get("architecture"):
                        confirmed_phases.append("architecture")
                    if artifacts.get("final_prompt"):
                        confirmed_phases.append("final_prompt")
                uploaded_docs = list(meta.get("uploaded_docs", []) or [])
            except Exception:
                pass

        # 追加新消息
        chat_history.append({"role": "user", "content": new_message})

        # 确保 DB 记录存在
        await self._ensure_project_record(project_id, {
            "project_id": project_id,
            "project_name": project_name,
            "user_requirement": chat_history[0].get("content", "") if chat_history else new_message,
        }, user_id)
        await self._update_project_status(project_id, "running")

        # ★ 构建 initial_state：恢复全部 state 而不是只恢复 chat_history
        initial_state = {
            "project_id": project_id,
            "user_id": str(user_id),
            "project_name": project_name,
            "user_requirement": chat_history[0].get("content", "") if chat_history else new_message,
            "chat_history": chat_history,
            "messages": [],
            "artifacts": artifacts,
            "confirmed_phases": confirmed_phases,
            "uploaded_docs": uploaded_docs,
            "current_phase": "user_message",
            "human_feedback": new_message,
        }

        self._track_task(
            project_id,
            self._run_graph_background(project_id, initial_state, user_id=user_id),
            kind="run",
        )

    async def resume_generation(self, project_id: str, feedback: str, user_id: int = 0):
        """恢复被 interrupt 暂停的图执行

        ★ B2 修复：当 graph 内存状态丢失（服务重启 / 后台任务已结束）时，
        current_state 为 None，旧代码直接 current_state.values.get() 会抛 AttributeError。
        现在 fallback 到 _restart_with_history 从磁盘重建 state。
        """
        from src.core.graph import graph

        config = {"configurable": {"thread_id": project_id}}

        # 获取当前状态
        current_state = await graph.aget_state(config)

        # ★ B2 修复：state 不在内存时走 _restart_with_history 重建，避免 AttributeError
        if not current_state or not current_state.values:
            logger.info("resume 时 state 已丢失，从磁盘重建", project_id=project_id)
            await self._restart_with_history(project_id, feedback, user_id)
            return

        # state 在内存 — 追加用户反馈到对话历史
        chat_history = list(current_state.values.get("chat_history", []))
        chat_history.append({"role": "user", "content": feedback})

        # ★ 同步更新 messages（保留 tool_calls 上下文）
        messages = list(current_state.values.get("messages", []))
        messages.append({"role": "user", "content": feedback})

        await graph.aupdate_state(config, {
            "chat_history": chat_history,
            "messages": messages,
            "human_feedback": feedback,
        })
        self._track_task(
            project_id,
            self._resume_graph_background(project_id, config),
            kind="resume",
        )

    async def _run_graph_background(
        self, project_id: str, initial_state: dict, user_id: int = 0
    ):
        """后台执行 LangGraph"""
        from src.core.graph import graph

        config = {"configurable": {"thread_id": project_id}}

        # 注入 user_id 供 get_llm 查询用户模型配置
        if user_id:
            initial_state["user_id"] = str(user_id)

        # 兜底：确保 DB 记录存在
        await self._ensure_project_record(project_id, initial_state, user_id)

        # 更新状态为 running
        await self._update_project_status(project_id, "running")

        # 订阅 EventBus 写入日志
        log_buffer = []

        async def _on_event(event: dict):
            log_buffer.append(event)
            if len(log_buffer) >= 10:
                await self._flush_logs(project_id, log_buffer)

        unsubscribe = event_bus.on(project_id, _on_event)

        try:
            # 发射 DAG 拓扑
            from src.core.graph import emit_dag_topology
            await emit_dag_topology(project_id, initial_state)

            async for step in graph.astream(initial_state, config):
                node_name = list(step.keys())[0]
                node_data = step[node_name]
                phase = node_data.get("current_phase", "") if isinstance(node_data, dict) else ""
                logger.info("Graph 步骤", node=node_name, phase=phase)

            # 检查是中断还是完成
            final_state = await graph.aget_state(config)
            next_nodes = final_state.next if hasattr(final_state, "next") else ()

            if next_nodes:
                # 图被中断（human_input），等待用户输入
                interrupt_node = next_nodes[0] if next_nodes else "unknown"
                logger.info("图已中断，等待用户输入", node=interrupt_node, project_id=project_id)
                await event_bus.emit(project_id, {
                    "event_type": "graph_paused",
                    "node": interrupt_node,
                    "phase": "waiting_input",
                    "detail": {
                        "interrupt_node": interrupt_node,
                        "message": "等待您的输入...",
                    },
                })
                return

            # 图真正完成
            await event_bus.emit(project_id, {
                "event_type": "completed",
                "node": "finalize",
                "phase": "completed",
                "detail": {
                    "summary": str(final_state.values.get("final_output", "")),
                    "current_phase": final_state.values.get("current_phase", ""),
                },
            })
            if log_buffer:
                await self._flush_logs(project_id, log_buffer)
            await self._finalize_project(project_id, final_state)
        except Exception as e:
            import traceback
            from pathlib import Path
            from src.config import settings
            tb = traceback.format_exc()
            err_str = str(e) if e else f"{type(e).__name__}: <no str>"
            logger.error("图执行异常", project_id=project_id, error=err_str, traceback=tb)

            # ★ 把完整 traceback 落盘到 output/{pid}/error.log，下次失败直接 cat 就能看
            try:
                err_dir = Path(settings.OUTPUT_DIR) / project_id
                err_dir.mkdir(parents=True, exist_ok=True)
                (err_dir / "error.log").write_text(
                    f"Time: {__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}\n"
                    f"Error: {err_str}\n"
                    f"ExceptionType: {type(e).__name__}\n\n"
                    f"{tb}",
                    encoding="utf-8",
                )
            except Exception as log_e:
                logger.warning("写入 error.log 失败", project_id=project_id, error=str(log_e))

            await event_bus.emit(project_id, {
                "event_type": "error",
                "node": "",
                "phase": "error",
                "detail": {
                    "error": err_str,
                    "exception_type": type(e).__name__,
                    "traceback": tb[-2000:],
                    "log_path": f"output/{project_id}/error.log",
                },
            })
            if log_buffer:
                await self._flush_logs(project_id, log_buffer)
            await self._persist_failed_project(project_id, config, e)
        finally:
            unsubscribe()

    async def _resume_graph_background(self, project_id: str, config: dict):
        """后台恢复图执行（从中断点继续）"""
        from src.core.graph import graph

        log_buffer = []

        async def _on_event(event: dict):
            log_buffer.append(event)
            if len(log_buffer) >= 10:
                await self._flush_logs(project_id, log_buffer)

        unsubscribe = event_bus.on(project_id, _on_event)

        try:
            async for step in graph.astream(None, config):
                node_name = list(step.keys())[0]
                node_data = step[node_name]
                phase = node_data.get("current_phase", "") if isinstance(node_data, dict) else ""
                logger.info("恢复执行", node=node_name, phase=phase)

            final_state = await graph.aget_state(config)
            next_nodes = final_state.next if hasattr(final_state, "next") else ()

            if next_nodes:
                interrupt_node = next_nodes[0] if next_nodes else "unknown"
                logger.info("图再次中断", node=interrupt_node, project_id=project_id)
                await event_bus.emit(project_id, {
                    "event_type": "graph_paused",
                    "node": interrupt_node,
                    "phase": "waiting_input",
                    "detail": {
                        "interrupt_node": interrupt_node,
                        "message": "等待您的输入...",
                    },
                })
                return

            await event_bus.emit(project_id, {
                "event_type": "completed",
                "node": "finalize",
                "phase": "completed",
                "detail": {
                    "summary": str(final_state.values.get("final_output", "")),
                    "current_phase": final_state.values.get("current_phase", ""),
                },
            })
            if log_buffer:
                await self._flush_logs(project_id, log_buffer)
            await self._finalize_project(project_id, final_state)
        except Exception as e:
            logger.error("恢复执行异常", project_id=project_id, error=str(e))
            await event_bus.emit(project_id, {
                "event_type": "error",
                "node": "",
                "phase": "error",
                "detail": {"error": str(e)},
            })
            if log_buffer:
                await self._flush_logs(project_id, log_buffer)
            await self._persist_failed_project(project_id, config, e)
        finally:
            unsubscribe()

    async def _flush_logs(self, project_id: str, buffer: list):
        """将事件缓冲写入 agent_logs 表"""
        try:
            from src.core.database import AsyncSessionLocal
            from src.services.log_service import LogService

            async with AsyncSessionLocal() as session:
                log_service = LogService(session)
                logs_to_write = []
                for event in buffer:
                    logs_to_write.append({
                        "project_id": project_id,
                        "node": event.get("node", ""),
                        "event_type": event.get("event_type", ""),
                        "level": "error" if event.get("event_type") == "node_error" else "info",
                        "content": json.dumps(event.get("detail", {}), ensure_ascii=False)[:2000],
                        "metadata": event,
                    })
                if logs_to_write:
                    await log_service.write_logs_batch(logs_to_write)
            buffer.clear()
        except Exception as e:
            logger.warning("写入 agent 日志失败", error=str(e))
            buffer.clear()

    async def _ensure_project_record(self, project_id: str, initial_state: dict, user_id: int = 0):
        """确保 DB 中存在项目记录"""
        try:
            from src.core.database import AsyncSessionLocal
            from src.models.project import ProjectMemory
            from sqlalchemy import select

            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(ProjectMemory).where(ProjectMemory.project_id == project_id)
                )
                project = result.scalar_one_or_none()
                if project:
                    return

                req_text = initial_state.get("user_requirement", "")
                proj_name = initial_state.get("project_name", "") or project_id
                project = ProjectMemory(
                    project_id=project_id,
                    user_id=user_id or None,
                    project_name=proj_name,
                    requirement_summary=req_text[:500] if req_text else "",
                    requirement_full=req_text,
                    tech_stack=initial_state.get("tech_stack_hint") or {},
                    status="running",
                )
                session.add(project)
                await session.commit()
                logger.info("项目记录创建成功", project_id=project_id)
        except Exception as e:
            logger.warning("创建项目记录失败", project_id=project_id, error=str(e))

    async def _update_project_status(self, project_id: str, status: str):
        """更新项目状态"""
        try:
            from src.core.database import AsyncSessionLocal
            from src.models.project import ProjectMemory
            from sqlalchemy import select

            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(ProjectMemory).where(ProjectMemory.project_id == project_id)
                )
                project = result.scalar_one_or_none()
                if project:
                    project.status = status
                    if status == "failed":
                        project.success = False
                    await session.commit()
        except Exception as e:
            logger.warning("更新项目状态失败", project_id=project_id, status=status, error=str(e))

    async def _finalize_project(self, project_id: str, final_state):
        """完成项目：持久化 trace + 状态"""
        from datetime import datetime, timezone

        try:
            from src.core.database import AsyncSessionLocal
            from src.models.project import ProjectMemory
            from sqlalchemy import select

            values = final_state.values if hasattr(final_state, "values") else final_state

            agent_trace = values.get("agent_trace", [])
            if not isinstance(agent_trace, list):
                agent_trace = []

            total_tokens = sum(
                (t.get("tokens", {}).get("input", 0) + t.get("tokens", {}).get("output", 0))
                if isinstance(t.get("tokens"), dict) else 0
                for t in agent_trace
            )
            total_llm_calls = len([t for t in agent_trace if t.get("status") == "success"])

            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(ProjectMemory).where(ProjectMemory.project_id == project_id)
                )
                project = result.scalar_one_or_none()
                if project:
                    project.status = "completed"
                    project.success = True
                    project.completed_at = datetime.now(timezone.utc)
                    project.agent_trace = agent_trace
                    project.total_tokens = total_tokens
                    project.total_llm_calls = total_llm_calls
                    project.requirement_full = values.get("user_requirement", "")
                    await session.commit()
                    logger.info("项目已持久化", project_id=project_id, trace_count=len(agent_trace))
        except Exception as e:
            logger.warning("持久化项目失败", project_id=project_id, error=str(e))
            await self._update_project_status(project_id, "completed")

    async def _persist_failed_project(self, project_id: str, config: dict, error: Exception):
        """失败项目持久化"""
        from datetime import datetime, timezone

        try:
            from src.core.graph import graph
            from src.core.database import AsyncSessionLocal
            from src.models.project import ProjectMemory
            from sqlalchemy import select

            partial_state = None
            try:
                graph_state = await graph.aget_state(config)
                if graph_state and graph_state.values:
                    partial_state = graph_state.values
            except Exception:
                pass

            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(ProjectMemory).where(ProjectMemory.project_id == project_id)
                )
                project = result.scalar_one_or_none()
                if not project:
                    req_text = partial_state.get("user_requirement", "") if partial_state else ""
                    proj_name = partial_state.get("project_name", "") if partial_state else ""
                    project = ProjectMemory(
                        project_id=project_id,
                        project_name=proj_name or project_id,
                        requirement_summary=req_text[:500] if req_text else "",
                        requirement_full=req_text,
                        status="failed",
                        success=False,
                        completed_at=datetime.now(timezone.utc),
                    )
                    session.add(project)
                    await session.commit()
                    return

                project.status = "failed"
                project.success = False
                project.completed_at = datetime.now(timezone.utc)

                error_entry = {
                    "node": "system",
                    "status": "error",
                    "error": str(error)[:1000],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                existing_errors = project.error_log if isinstance(project.error_log, list) else []
                existing_errors.append(error_entry)
                project.error_log = existing_errors

                if partial_state:
                    agent_trace = partial_state.get("agent_trace", [])
                    if isinstance(agent_trace, list):
                        project.agent_trace = agent_trace
                    project.requirement_full = partial_state.get("user_requirement", "")

                await session.commit()
                logger.info("失败项目已持久化", project_id=project_id)
        except Exception as e:
            logger.warning("持久化失败项目异常", project_id=project_id, error=str(e))
            await self._update_project_status(project_id, "failed")
