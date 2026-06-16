"""Agent 装饰器 — trace 收集 + OpenTelemetry + EventBus + 错误兜底（v3 简化版）

v3 重构说明：
- 旧的 @agent_node 装饰器绑定了按 requirements/architect/docs_writer 三种类型硬编码的
  摘要提取 / 持久化逻辑（_extract_output_summary / _extract_persistable_content 等），
  这些在对话式 Agent 架构下已不再适用（产出统一为 state.artifacts，无强类型模型）。
- 保留：trace 收集、OpenTelemetry span、错误兜底、EventBus 事件发射。
- 持久化逻辑改为通用：把 state.artifacts 快照存入 agent_outputs 表。
- 当前 graph.py 的节点未使用此装饰器，但保留供未来子能力（如独立的检索/校验子任务）复用。
"""
from __future__ import annotations
import asyncio
import functools
import json
import traceback
import time
from datetime import datetime, timezone
from typing import Callable

import structlog
from opentelemetry import trace

logger = structlog.get_logger()
tracer = trace.get_tracer("fullstack-ai-agents")

# Agent 显示名映射
AGENT_DISPLAY_NAMES = {
    "agent": "AI 架构师",
    "tool_executor": "工具执行",
    "human_input": "用户输入",
    "finalize": "完成",
}


def _emit_event(state, event_type: str, detail: dict, agent_name: str = ""):
    """同步发射 EventBus 事件（在非 async 上下文中使用 emit_sync）"""
    try:
        from src.core.event_bus import event_bus
        project_id = getattr(state, "project_id", "")
        if not project_id:
            return
        event = {
            "event_type": event_type,
            "node": agent_name,
            "phase": getattr(state, "current_phase", ""),
            "detail": detail,
        }
        event_bus.emit_sync(project_id, event)
    except Exception:
        pass  # EventBus 不可用时静默忽略


def _build_trace_record(name: str, status: str, elapsed_ms: float, result: dict = None, error: str = None) -> dict:
    """构建 trace 记录"""
    record = {
        "node": name,
        "display_name": AGENT_DISPLAY_NAMES.get(name, name),
        "status": status,
        "duration_ms": round(elapsed_ms, 1),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if result:
        # v3：通用产出摘要 —— 报告 artifacts 的 key 列表
        artifacts = result.get("artifacts") if isinstance(result, dict) else None
        if isinstance(artifacts, dict) and artifacts:
            record["output_summary"] = {"artifacts": list(artifacts.keys())}
        if "model_used" in result:
            record["model_used"] = result["model_used"]
        if "tokens_used" in result:
            record["tokens"] = result["tokens_used"]
    if error:
        record["error"] = error[:500]
    return record


def _append_trace(state, trace_record: dict):
    """将 trace 记录追加到 state.agent_trace（in-place 修改）"""
    try:
        if hasattr(state, "agent_trace") and isinstance(state.agent_trace, list):
            state.agent_trace.append(trace_record)
        elif isinstance(state, dict) and "agent_trace" in state:
            if not isinstance(state["agent_trace"], list):
                state["agent_trace"] = []
            state["agent_trace"].append(trace_record)
    except Exception:
        pass


async def _persist_agent_output(project_id: str, name: str, result: dict, elapsed_ms: float):
    """将 Agent 产出（artifacts 快照）异步持久化到 agent_outputs 表"""
    try:
        from src.core.database import AsyncSessionLocal
        from src.models.agent_output import AgentOutput

        artifacts = result.get("artifacts", {}) if isinstance(result, dict) else {}
        content = {"artifacts": {k: (v[:2000] if isinstance(v, str) else v) for k, v in (artifacts or {}).items()}}
        summary = "artifacts: " + ", ".join((artifacts or {}).keys()) if artifacts else ""

        async with AsyncSessionLocal() as session:
            record = AgentOutput(
                project_id=project_id,
                node=name,
                output_type="generic",
                content=json.dumps(content, ensure_ascii=False, default=str),
                summary=summary[:500],
                status="success",
                duration_ms=round(elapsed_ms, 1),
                model_used=result.get("model_used", ""),
                tokens_used=result.get("tokens_used", 0) or 0,
            )
            session.add(record)
            await session.commit()
    except Exception as e:
        logger.warning("持久化 Agent 产出失败", agent=name, error=str(e))


def agent_node(name: str, max_retries: int = 1, display_name: str = ""):
    """Agent 节点装饰器 — 自动添加:
    1. OpenTelemetry span 追踪
    2. try/except 错误兜底
    3. 执行时间记录
    4. 失败重试（可配置）
    5. EventBus 事件发射 (node_start / node_complete / node_error)
    6. Trace 数据收集
    """
    _display = display_name or AGENT_DISPLAY_NAMES.get(name, name)

    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(state, *args, **kwargs) -> dict:
            project_id = getattr(state, "project_id", "")

            # 发射 node_start 事件
            _emit_event(state, "node_start", {
                "status": "running",
                "agent": name,
                "display_name": _display,
            }, agent_name=name)

            for attempt in range(max_retries):
                with tracer.start_as_current_span(
                    f"agent.{name}",
                    attributes={
                        "agent.name": name,
                        "agent.attempt": attempt + 1,
                        "project.id": project_id,
                        "phase": getattr(state, "current_phase", ""),
                    },
                ) as span:
                    start = time.monotonic()
                    try:
                        result = await func(state, *args, **kwargs)
                        elapsed = (time.monotonic() - start) * 1000
                        span.set_attribute("agent.duration_ms", elapsed)
                        span.set_attribute("agent.status", "success")
                        logger.info(f"{name} 完成", duration_ms=round(elapsed, 1))

                        # 构建 enriched detail
                        detail = {
                            "status": "success",
                            "duration_ms": round(elapsed, 1),
                            "result_phase": result.get("current_phase", "") if isinstance(result, dict) else "",
                            "display_name": _display,
                        }
                        if isinstance(result, dict):
                            artifacts = result.get("artifacts") or {}
                            if artifacts:
                                detail["output_summary"] = {"artifacts": list(artifacts.keys())}
                            if "model_used" in result:
                                detail["model_used"] = result["model_used"]

                        _emit_event(state, "node_complete", detail, agent_name=name)

                        # 追加 trace 记录（同时写入返回值，确保 LangGraph 合并到 checkpoint）
                        trace_record = _build_trace_record(name, "success", elapsed, result=result)
                        _append_trace(state, trace_record)
                        if isinstance(result, dict):
                            result["agent_trace"] = list(getattr(state, "agent_trace", None) or
                                                          (state.get("agent_trace", []) if isinstance(state, dict) else []))

                        # 异步持久化中间产出到 agent_outputs 表（不阻塞主流程）
                        try:
                            asyncio.create_task(_persist_agent_output(project_id, name, result or {}, elapsed))
                        except Exception:
                            pass

                        return result
                    except Exception as e:
                        elapsed = (time.monotonic() - start) * 1000
                        span.set_attribute("agent.duration_ms", elapsed)
                        span.set_attribute("agent.status", "error")
                        span.set_attribute("error.message", str(e))
                        span.record_exception(e)

                        logger.error(
                            f"{name} 执行失败",
                            attempt=attempt + 1,
                            error=str(e),
                            traceback=traceback.format_exc(),
                        )

                        if attempt < max_retries - 1:
                            logger.info(f"{name} 重试中", attempt=attempt + 2)
                            continue

                        # 发射 node_error 事件
                        _emit_event(state, "node_error", {
                            "status": "error",
                            "duration_ms": round(elapsed, 1),
                            "error": str(e)[:300],
                            "display_name": _display,
                        }, agent_name=name)

                        return _fallback_result(name, state, e)

        return wrapper
    return decorator


def _fallback_result(name: str, state, error: Exception) -> dict:
    """Agent 最终失败时的降级结果"""
    error_msg = f"{name} 执行失败: {str(error)}"
    current_errors = list(getattr(state, "errors", []) or [])
    current_errors.append(error_msg)

    fallback = {
        "current_phase": f"{name}_failed",
        "errors": current_errors,
        "messages": [{"role": "system", "content": f"⚠️ {name}({AGENT_DISPLAY_NAMES.get(name, name)}) 遇到错误: {str(error)[:200]}"}],
    }

    # 持久化 trace 记录
    trace_record = {
        "node": name,
        "display_name": AGENT_DISPLAY_NAMES.get(name, name),
        "status": "error",
        "duration_ms": 0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error": str(error)[:500],
    }

    _append_trace(state, trace_record)
    fallback["agent_trace"] = list(getattr(state, "agent_trace", None) or
                                    (state.get("agent_trace", []) if isinstance(state, dict) else []))

    return fallback
