"""进程内事件总线 — 修复版（多订阅者扇出广播）

修复要点：
- 旧实现每个 project_id 只有一个 asyncio.Queue，多个订阅者（SSE 流 + 日志写入器）
  共享同一队列。asyncio.Queue 的每个事件只会被一个 getter 取走，导致事件被瓜分，
  前端只能收到一半事件 → 节点结果丢失、看似并行。
- 新实现：每个订阅者拥有独立队列，emit 时广播到该 project 的所有订阅者队列。
"""
from __future__ import annotations
import asyncio
from collections import defaultdict
from datetime import datetime
from typing import AsyncGenerator
import structlog

logger = structlog.get_logger()


class EventBus:
    """进程内事件总线，基于 asyncio.Queue 实现 pub/sub（扇出广播）"""

    def __init__(self):
        # project_id -> 该项目所有订阅者的独立队列集合
        self._subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._lock = asyncio.Lock()

    def _prepare(self, project_id: str, event: dict):
        if "timestamp" not in event:
            event["timestamp"] = datetime.now().isoformat()
        if "project_id" not in event:
            event["project_id"] = project_id

    def _broadcast(self, project_id: str, event: dict):
        """向该项目的所有订阅者队列投递事件（非阻塞，满则丢弃单个订阅者）"""
        for queue in list(self._subscribers.get(project_id, ())):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                logger.warning("EventBus 队列已满，丢弃事件", project_id=project_id)

    async def emit(self, project_id: str, event: dict):
        """异步发布事件（广播到所有订阅者）"""
        self._prepare(project_id, event)
        self._broadcast(project_id, event)

    def emit_sync(self, project_id: str, event: dict):
        """同步发射（用于非 async 上下文，如路由函数）"""
        self._prepare(project_id, event)
        self._broadcast(project_id, event)

    def _register(self, project_id: str) -> asyncio.Queue:
        """注册一个新订阅者队列（同步，便于在 await 前抢占注册避免丢首批事件）"""
        queue: asyncio.Queue = asyncio.Queue(maxsize=1000)
        self._subscribers[project_id].add(queue)
        return queue

    def _unregister(self, project_id: str, queue: asyncio.Queue):
        subs = self._subscribers.get(project_id)
        if subs is not None:
            subs.discard(queue)
            if not subs:
                self._subscribers.pop(project_id, None)

    async def subscribe(self, project_id: str) -> AsyncGenerator[dict, None]:
        """订阅事件流 — 每个订阅者获得独立队列"""
        queue = self._register(project_id)
        try:
            while True:
                event = await asyncio.wait_for(queue.get(), timeout=600)
                yield event
                if event.get("event_type") in ("completed", "error"):
                    break
        except asyncio.TimeoutError:
            logger.warning("SSE 订阅超时", project_id=project_id)
            yield {"event_type": "error", "detail": {"error": "订阅超时"}}
        finally:
            self._unregister(project_id, queue)

    async def ensure_queue(self, project_id: str):
        """兼容旧接口 — 扇出实现下订阅者各自持有队列，无需预创建，保留空实现"""
        return None

    def on(self, project_id: str, callback) -> callable:
        """注册事件回调，返回取消订阅函数（独立队列，不与 SSE 竞争事件）"""
        queue = self._register(project_id)
        _cancelled = False

        async def _listener():
            try:
                while not _cancelled:
                    try:
                        event = await asyncio.wait_for(queue.get(), timeout=600)
                        await callback(event)
                        if event.get("event_type") in ("completed", "error"):
                            break
                    except asyncio.TimeoutError:
                        break
            finally:
                self._unregister(project_id, queue)

        task = asyncio.create_task(_listener())

        def _unsubscribe():
            nonlocal _cancelled
            _cancelled = True
            task.cancel()

        return _unsubscribe

    def cleanup(self, project_id: str):
        """手动清理该项目所有订阅者队列"""
        self._subscribers.pop(project_id, None)


# 全局单例
event_bus = EventBus()
