"""项目路由 — /api/v2/generate, /api/v2/projects, /api/v2/chat"""
import json
import zipfile
from io import BytesIO
from pathlib import Path
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request, Query, UploadFile, File
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.auth import get_current_user, decode_token_optional
from src.core.event_bus import event_bus
from src.core.graph import graph
from src.core.cache import redis_client
from src.core.exceptions import RateLimitError
from src.services.project_service import ProjectService
from src.services.generation_service import GenerationService
from src.schemas.project import GenerateRequest, GenerateResponse
from src.config import settings

router = APIRouter(tags=["项目"])


class MessageRequest(BaseModel):
    """用户消息请求"""
    message: str = Field(min_length=1, max_length=10000)


class ConfirmRequest(BaseModel):
    """确认请求"""
    action: str = Field(pattern="^(approve|revise|skip)$")
    feedback: str = None


async def check_rate_limit(request: Request, user: dict = Depends(get_current_user)):
    """按用户 + IP 双维度限流

    ★ B7 修复：
    1. Redis 不可用时降级放行（不抛 500），避免基础设施抖动拖垮全站核心 API。
    2. incr + expire 用 Lua 脚本原子化，避免 incr 后崩溃导致 key 永不过期、IP 被锁死。
    """
    try:
        client_ip = request.client.host if request.client else "unknown"
        user_id = user["user_id"]

        # 原子化的 incr + expire（仅首次设置 TTL），避免竞态导致永久锁死
        incr_expire_script = """
        local cnt = redis.call('INCR', KEYS[1])
        if cnt == 1 then
            redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
        end
        return cnt
        """

        ip_key = f"{settings.REDIS_KEY_PREFIX}rate:ip:{client_ip}"
        ip_count = await redis_client.eval(
            incr_expire_script, 1, ip_key, settings.RATE_LIMIT_PERIOD
        )
        if ip_count > settings.RATE_LIMIT_REQUESTS:
            raise RateLimitError("IP rate limit exceeded")

        user_key = f"{settings.REDIS_KEY_PREFIX}rate:user:{user_id}"
        user_count = await redis_client.eval(
            incr_expire_script, 1, user_key, settings.RATE_LIMIT_PERIOD
        )
        user_limit = settings.RATE_LIMIT_REQUESTS * 2
        if user_count > user_limit:
            raise RateLimitError("User rate limit exceeded")
    except RateLimitError:
        # 真正的限流命中 — 正常抛出，让上游返回 429
        raise
    except Exception as e:
        # Redis 故障（连接拒绝 / 超时）— 降级放行，不让基础设施抖动拖垮核心 API
        # 仅记录日志，不阻塞业务
        import structlog
        structlog.get_logger().warning(
            "限流 Redis 不可用，降级放行", error=str(e)
        )


@router.post("/api/v2/generate", response_model=GenerateResponse)
async def generate(
    req: GenerateRequest,
    request: Request,
    user: dict = Depends(get_current_user),
    _: None = Depends(check_rate_limit),
    session: AsyncSession = Depends(get_session),
):
    """创建新项目并开始对话"""
    service = ProjectService(session, redis_client)
    return await service.create_generation(req, user["user_id"], ip=request.client.host)


@router.get("/api/v2/generate/{project_id}/stream")
async def stream_progress(
    project_id: str,
    token: str = Query(default=""),
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False)),
):
    """SSE 流式推送 — 支持 header 或 query param 双模式鉴权"""
    jwt_token = ""
    if credentials and credentials.credentials:
        jwt_token = credentials.credentials
    elif token:
        jwt_token = token

    if not jwt_token:
        raise HTTPException(status_code=401, detail="Missing authentication")

    user = decode_token_optional(jwt_token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid token")

    async def event_generator() -> AsyncGenerator[str, None]:
        already_running = False
        try:
            from src.core.database import AsyncSessionLocal
            from src.models.project import ProjectMemory
            from sqlalchemy import select

            async with AsyncSessionLocal() as db_session:
                result = await db_session.execute(
                    select(ProjectMemory).where(ProjectMemory.project_id == project_id)
                )
                project = result.scalar_one_or_none()
                if project and project.status == "running":
                    already_running = True
        except Exception:
            pass

        if not already_running:
            # ★ B12 修复：SSE 断线重连时，第一个连接刚关但 project.status 还没被
            # 后台任务改成 running，第二个连接会误判 not already_running 而二次
            # 调用 start_generation，导致两个 graph 并发跑同一 thread_id、状态互相覆盖。
            # 用 Redis SETNX 加短时分布式锁保证启动幂等。
            gen_service = GenerationService(redis_client)
            lock_key = f"{settings.REDIS_KEY_PREFIX}gen_lock:{project_id}"
            try:
                # SET NX EX：仅当 key 不存在时设置，30 秒自动过期（兜底释放）
                acquired = await redis_client.set(lock_key, "1", nx=True, ex=30)
            except Exception:
                # Redis 故障时退化为旧逻辑（不阻塞业务）
                acquired = True
            if acquired:
                try:
                    await gen_service.start_generation(project_id, user_id=user["user_id"])
                except ValueError as e:
                    yield f"data: {json.dumps({'error': str(e)})}\n\n"
                    return
                finally:
                    # 启动成功后释放锁，允许后续必要的恢复（如服务重启后重连）
                    try:
                        await redis_client.delete(lock_key)
                    except Exception:
                        pass
            else:
                # 其它连接正在启动 generation，本连接只订阅事件流即可
                pass

        if already_running:
            try:
                from src.core.database import AsyncSessionLocal
                from src.models.project import ProjectMemory
                from sqlalchemy import select

                async with AsyncSessionLocal() as db_session:
                    result = await db_session.execute(
                        select(ProjectMemory).where(ProjectMemory.project_id == project_id)
                    )
                    project = result.scalar_one_or_none()
                    if project:
                        snapshot = {
                            "project_id": project_id,
                            "status": project.status,
                            "agent_trace": project.agent_trace or [],
                            "total_tokens": project.total_tokens or 0,
                            "total_llm_calls": project.total_llm_calls or 0,
                        }
                        yield f"data: {json.dumps({'event_type': 'state_snapshot', 'detail': snapshot}, ensure_ascii=False, default=str)}\n\n"
            except Exception:
                pass

        try:
            # ★ 修复 SSE 中断：每 15 秒发一个心跳包（event: ping / data: :heartbeat）
            # 防止 LLM 流式输出（可能 30s+ 没事件）时被 nginx/CDN/浏览器代理掐断
            # 同时为单次 EventSource 加上长超时保护（最多 10 分钟主动断开让前端重连拿最新状态）
            import asyncio
            HEARTBEAT_INTERVAL = 15  # 秒
            MAX_STREAM_DURATION = 600  # 10 分钟
            loop_start = asyncio.get_event_loop().time()
            event_iter = event_bus.subscribe(project_id).__aiter__()
            while True:
                # 主动超时（防止僵尸连接）
                elapsed = asyncio.get_event_loop().time() - loop_start
                if elapsed > MAX_STREAM_DURATION:
                    yield "data: {\"event_type\": \"stream_timeout\", \"detail\": {\"message\": \"SSE 长连接超时，前端请重连\"}}\n\n"
                    break

                # 尝试在 15s 内拿到一个事件
                try:
                    evt = await asyncio.wait_for(event_iter.__anext__(), timeout=HEARTBEAT_INTERVAL)
                    yield f"data: {json.dumps(evt, ensure_ascii=False, default=str)}\n\n"
                except StopAsyncIteration:
                    # ★ async generator 正常结束 — event_bus.subscribe 收到 completed/error 后 break
                    # 这是正常的流关闭信号（不是异常），SSE 流应该正常结束
                    break
                except asyncio.TimeoutError:
                    # 15s 静默，发一个 SSE 注释行（不是 data 事件，不触发前端 handler）保持连接
                    yield ": heartbeat\n\n"
        except Exception as e:
            # ★ 修复：把 traceback 一起 push 给前端，避免"未知错误"啥也看不到
            import traceback as _tb
            tb_str = _tb.format_exc()
            print(f"[SSE 路由异常] project_id={project_id} type={type(e).__name__} err={e!r}\n{tb_str}", flush=True)
            yield f"data: {json.dumps({'event_type': 'error', 'detail': {'error': f'{type(e).__name__}: {e}', 'exception_type': type(e).__name__, 'traceback': tb_str[-2000:]}}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/api/v2/projects/{project_id}/message")
async def send_message(
    project_id: str,
    req: MessageRequest,
    request: Request,
    user: dict = Depends(get_current_user),
    _: None = Depends(check_rate_limit),
):
    """发送用户消息，继续对话"""
    gen_service = GenerationService(redis_client)
    try:
        await gen_service.send_message(project_id, req.message, user_id=user["user_id"])
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    from src.repositories.audit_repo import AuditLogRepository
    from src.core.database import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        audit_repo = AuditLogRepository(session)
        await audit_repo.log(
            user["user_id"], "message", f"/api/v2/projects/{project_id}/message",
            details={"project_id": project_id, "message": req.message[:100]},
            ip=request.client.host,
        )

    return {"project_id": project_id, "status": "sent", "message": "消息已发送"}


@router.post("/api/v2/projects/{project_id}/confirm")
async def confirm_action(
    project_id: str,
    req: ConfirmRequest,
    user: dict = Depends(get_current_user),
):
    """用户确认/修改/跳过"""
    gen_service = GenerationService(redis_client)
    feedback = req.feedback or req.action
    await gen_service.resume_generation(project_id, feedback, user_id=user["user_id"])
    return {"project_id": project_id, "status": "resumed", "action": req.action}


@router.post("/api/v2/projects/{project_id}/interrupt")
async def interrupt_project(
    project_id: str,
    user: dict = Depends(get_current_user),
):
    """中断项目执行 — 清理 Redis 状态 + 标记项目 failed + 通知 SSE 订阅者"""
    # 清理 Redis 中的项目初始状态
    await redis_client.delete(f"{settings.REDIS_KEY_PREFIX}project:{project_id}")

    # 通知所有 SSE 订阅者中断事件（随后关闭流）
    await event_bus.emit(project_id, {
        "event_type": "interrupted",
        "node": "system",
        "phase": "interrupted",
        "detail": {"message": "用户中断了执行"},
    })

    # 更新数据库状态
    try:
        from src.core.database import AsyncSessionLocal
        from src.models.project import ProjectMemory
        from sqlalchemy import select
        from datetime import datetime, timezone

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(ProjectMemory).where(ProjectMemory.project_id == project_id)
            )
            project = result.scalar_one_or_none()
            if project and project.status == "running":
                project.status = "failed"
                project.success = False
                project.completed_at = datetime.now(timezone.utc)
                error_entry = {
                    "node": "system",
                    "status": "error",
                    "error": "用户手动中断",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                existing = project.error_log if isinstance(project.error_log, list) else []
                existing.append(error_entry)
                project.error_log = existing
                await session.commit()
    except Exception as e:
        import structlog
        structlog.get_logger().warning("中断时更新项目状态失败", project_id=project_id, error=str(e))

    return {"project_id": project_id, "status": "interrupted"}


@router.post("/api/v2/projects/{project_id}/upload")
async def upload_document(
    project_id: str,
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
):
    """
    上传文档并解析 — 解析后的文本存入项目上下文，供 Agent 作为参考材料。
    支持 PDF / Word / Markdown / TXT / CSV / JSON / 代码文件。
    """
    from src.utils.doc_parser import parse_document, get_file_summary, SUPPORTED_EXTENSIONS
    from pathlib import Path as PathLib

    # 读取文件内容
    content_bytes = await file.read()
    if not content_bytes:
        raise HTTPException(400, "文件为空")

    # 文件大小限制（10MB）
    if len(content_bytes) > 10 * 1024 * 1024:
        raise HTTPException(413, "文件过大（最大 10MB）")

    filename = file.filename or "uploaded.txt"

    # 解析文档
    try:
        text = parse_document(filename, content_bytes)
    except ValueError as e:
        raise HTTPException(400, str(e))

    # 存储解析后的文档到项目目录
    output_dir = PathLib(settings.OUTPUT_DIR) / project_id / "uploads"
    output_dir.mkdir(parents=True, exist_ok=True)

    # 保存原始文件
    original_path = output_dir / filename
    with open(original_path, "wb") as f:
        f.write(content_bytes)

    # 保存解析后的文本（供 Agent 读取）
    safe_stem = PathLib(filename).stem.replace(" ", "_")
    text_path = output_dir / f"{safe_stem}.txt"
    with open(text_path, "w", encoding="utf-8") as f:
        f.write(text)

    # 将文档摘要注入到 LangGraph state（作为上下文）
    summary = get_file_summary(text, max_length=2000)
    config = {"configurable": {"thread_id": project_id}}
    try:
        state = await graph.aget_state(config)
        if state and state.values:
            existing_uploads = state.values.get("uploaded_docs", [])
            existing_uploads.append({
                "filename": filename,
                "text_path": str(text_path),
                "char_count": len(text),
                "summary": summary,
                "vectorized": True,
            })
            await graph.aupdate_state(config, {"uploaded_docs": existing_uploads})
    except Exception:
        pass

    # 文档向量化存入 ChromaDB（供 Agent 按需检索）
    # ★ B8 修复：vectorize_document 是同步函数，内部触发 OpenAI Embeddings 同步 HTTP
    # 请求（可能数秒到数十秒），在 async 路由中直接调用会阻塞整个 worker 事件循环，
    # 导致期间所有 SSE / API 卡顿。用 asyncio.to_thread 推到线程池执行。
    import asyncio
    chunks_created = 0
    try:
        from src.core.doc_vectorizer import vectorize_document
        chunks_created = await asyncio.to_thread(
            vectorize_document, project_id, filename, text
        )
    except Exception as e:
        import structlog
        structlog.get_logger().warning("文档向量化失败", filename=filename, error=str(e))

    return {
        "status": "ok",
        "filename": filename,
        "char_count": len(text),
        "chunks_created": chunks_created,
        "vectorized": chunks_created > 0,
        "preview": get_file_summary(text, max_length=300),
    }


class ChatHistoryRequest(BaseModel):
    chat_history: list


@router.post("/api/v2/projects/{project_id}/chat-history")
async def save_chat_history(
    project_id: str,
    req: ChatHistoryRequest,
    user: dict = Depends(get_current_user),
):
    """保存对话历史到磁盘"""
    output_dir = Path(settings.OUTPUT_DIR) / project_id
    if not output_dir.exists():
        output_dir.mkdir(parents=True, exist_ok=True)

    meta_path = output_dir / "project.json"
    meta = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    meta["chat_history"] = req.chat_history
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"project_id": project_id, "status": "saved"}


@router.get("/api/v2/projects/{project_id}/chat-history")
async def get_chat_history(
    project_id: str,
    user: dict = Depends(get_current_user),
):
    """读取对话历史 — 优先 project.json，兜底 LangGraph 内存"""
    # 1. 从 project.json 读取
    meta_path = Path(settings.OUTPUT_DIR) / project_id / "project.json"
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("chat_history"):
                return {
                    "project_id": project_id,
                    "project_name": meta.get("project_name", ""),
                    "chat_history": meta["chat_history"],
                }
        except Exception:
            pass

    # 2. 兜底：LangGraph 内存
    config = {"configurable": {"thread_id": project_id}}
    try:
        state = await graph.aget_state(config)
        if state and state.values:
            return {
                "project_id": project_id,
                "project_name": state.values.get("project_name", ""),
                "chat_history": state.values.get("chat_history", []),
            }
    except Exception:
        pass

    # 3. 都没有 → 返回空（不报错）
    return {"project_id": project_id, "project_name": "", "chat_history": []}


@router.get("/api/v2/projects")
async def list_projects(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str = Query(default=None),
    search: str = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_order: str = Query(default="desc"),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    service = ProjectService(session, redis_client)
    return await service.list_projects_paginated(
        user_id=user["user_id"],
        page=page, page_size=page_size,
        status=status, search=search,
        sort_by=sort_by, sort_order=sort_order,
    )


@router.get("/api/v2/projects/{project_id}")
async def get_project(
    project_id: str,
    user: dict = Depends(get_current_user),
):
    """获取项目详情"""
    # 优先从磁盘读取（已完成的项目）
    output_dir = Path(settings.OUTPUT_DIR) / project_id
    if output_dir.exists():
        files = []
        for file in sorted(output_dir.rglob("*")):
            if file.is_file() and file.name != "project.json":
                try:
                    content = file.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    content = "[二进制文件]"
                files.append({
                    "file_path": str(file.relative_to(output_dir)),
                    "content": content,
                })
        meta_path = output_dir / "project.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

        # 优先从 LangGraph state 读取文档数据（如果还在内存中）
        doc_data = {}
        try:
            config = {"configurable": {"thread_id": project_id}}
            state = await graph.aget_state(config)
            if state and state.values:
                doc_data = {
                    "chat_history": state.values.get("chat_history", []),
                    "artifacts": state.values.get("artifacts", {}),
                }
        except Exception:
            pass

        # Fallback: 从 project.json 读取（LangGraph state 已不在内存时）
        if not doc_data.get("chat_history"):
            doc_data["chat_history"] = meta.get("chat_history", [])
        if not doc_data.get("artifacts"):
            doc_data["artifacts"] = meta.get("artifacts", {})

        return {
            "project_id": project_id,
            "phase": "completed",
            "project_name": meta.get("project_name", ""),
            "requirement": meta.get("requirement", ""),
            "files": files,
            **doc_data,
        }

    # 回退到 LangGraph 内存（进行中的项目）
    config = {"configurable": {"thread_id": project_id}}
    try:
        state = await graph.aget_state(config)
        if state and state.values:
            return {
                "project_id": project_id,
                "phase": state.values.get("current_phase", ""),
                "project_name": state.values.get("project_name", ""),
                "chat_history": state.values.get("chat_history", []),
                "artifacts": state.values.get("artifacts", {}),
            }
    except Exception:
        pass
    raise HTTPException(status_code=404, detail="项目不存在")


@router.get("/api/v2/projects/{project_id}/trace")
async def get_project_trace(
    project_id: str,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """获取项目的 Agent 执行轨迹"""
    service = ProjectService(session, redis_client)
    trace = await service.get_project_trace(project_id, user["user_id"])
    if not trace:
        raise HTTPException(status_code=404, detail="项目不存在")
    return trace


@router.get("/api/v2/projects/{project_id}/live")
async def get_project_live(
    project_id: str,
    user: dict = Depends(get_current_user),
):
    """获取进行中项目的实时状态"""
    config = {"configurable": {"thread_id": project_id}}
    try:
        state = await graph.aget_state(config)
        if not state or not state.values:
            from src.core.database import AsyncSessionLocal
            from src.models.project import ProjectMemory
            from sqlalchemy import select

            async with AsyncSessionLocal() as db_session:
                result = await db_session.execute(
                    select(ProjectMemory).where(ProjectMemory.project_id == project_id)
                )
                project = result.scalar_one_or_none()
                if not project:
                    raise HTTPException(404, "项目不存在")
                return {
                    "project_id": project_id,
                    "status": project.status,
                    "phase": "completed" if project.status == "completed" else project.status,
                }

        values = state.values
        agent_trace = values.get("agent_trace", [])
        return {
            "project_id": project_id,
            "status": "running",
            "phase": values.get("current_phase", ""),
            "chat_history": values.get("chat_history", []),
            "stats": {
                "total_tokens": sum(t.get("tokens", 0) or 0 for t in agent_trace),
                "llm_calls": len([t for t in agent_trace if t.get("status") == "success"]),
                "duration_ms": sum(t.get("duration_ms", 0) or 0 for t in agent_trace),
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/api/v2/projects/{project_id}/download")
async def download_project(
    project_id: str,
    user: dict = Depends(get_current_user),
):
    """下载项目文档"""
    output_dir = Path(settings.OUTPUT_DIR) / project_id
    if not output_dir.exists():
        raise HTTPException(status_code=404, detail="项目输出不存在")

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in output_dir.rglob("*"):
            if file.is_file() and file.name != "project.json":
                zf.write(file, file.relative_to(output_dir))

    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={project_id}.zip"},
    )


@router.get("/api/v2/projects/{project_id}/download-file")
async def download_file(
    project_id: str,
    path: str = Query(..., description="相对于 OUTPUT_DIR 的文件路径"),
    user: dict = Depends(get_current_user),
):
    """下载单个导出文件（export_markdown 工具生成的 .md 文件）"""
    output_dir = Path(settings.OUTPUT_DIR)
    # 解析并规范化路径，防止路径穿越
    file_path = (output_dir / path).resolve()
    # 确保文件在 OUTPUT_DIR 范围内
    if not str(file_path).startswith(str(output_dir.resolve())):
        raise HTTPException(status_code=400, detail="无效的文件路径")
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")

    return FileResponse(
        path=str(file_path),
        filename=file_path.name,
        media_type="text/markdown",
    )


@router.delete("/api/v2/projects/{project_id}")
async def archive_project(
    project_id: str,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """归档（软删除）项目"""
    service = ProjectService(session, redis_client)
    success = await service.archive_project(project_id, user["user_id"])
    if not success:
        raise HTTPException(status_code=404, detail="项目不存在")
    return {"message": "项目已归档"}


@router.get("/api/v2/projects/{project_id}/logs")
async def get_project_logs(
    project_id: str,
    node: str = Query(default=None),
    level: str = Query(default=None),
    limit: int = Query(default=200, le=1000),
    offset: int = Query(default=0),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """获取项目的 Agent 执行日志"""
    from src.repositories.log_repo import AgentLogRepository
    repo = AgentLogRepository(session)
    logs = await repo.list_by_project(project_id, node=node, level=level, limit=limit, offset=offset)
    total = await repo.count_by_project(project_id, node=node, level=level)
    return {
        "logs": [
            {
                "id": log.id,
                "node": log.node,
                "event_type": log.event_type,
                "level": log.level,
                "content": log.content,
                "metadata": log.metadata_json,
                "timestamp": str(log.timestamp) if log.timestamp else None,
            }
            for log in logs
        ],
        "total": total,
    }
