"""Token 计数器 — 估算 LLM 上下文各部分 token 用量

使用 tiktoken (cl100k_base) 做编码估算，对不支持的模型自动降级为 len(text) // 3。
"""
from __future__ import annotations
import structlog

logger = structlog.get_logger()

_encoder = None


def _get_encoder():
    """延迟加载 tiktoken encoder（进程级单例）"""
    global _encoder
    if _encoder is None:
        try:
            import tiktoken
            _encoder = tiktoken.get_encoding("cl100k_base")
        except Exception as e:
            logger.warning("tiktoken 加载失败，降级为字符估算", error=str(e))
            _encoder = False  # 标记为已尝试但失败
    return _encoder if _encoder is not False else None


def count_tokens(text: str) -> int:
    """估算文本 token 数。优先用 tiktoken，失败时降级为 len(text) // 3。"""
    if not text:
        return 0
    enc = _get_encoder()
    if enc:
        try:
            return len(enc.encode(text))
        except Exception:
            pass
    # 中英文混合近似：3 字符 ≈ 1 token
    return max(1, len(text) // 3)


def estimate_context_breakdown(
    state,
    messages_to_send: list,
    system_prompt: str = "",
    artifacts_context: str = "",
    uploaded_docs_context: str = "",
) -> dict:
    """估算当前 LLM 调用的上下文各部分 token 数。

    Args:
        state: AgentState 实例
        messages_to_send: _build_messages 构建好的 LangChain 消息列表
        system_prompt: AGENT_SYSTEM 文本
        artifacts_context: _build_artifacts_context 输出
        uploaded_docs_context: 上传文档摘要文本

    Returns:
        包含 total, window_size, usage_ratio, breakdown 的字典
    """
    from src.config import settings

    # 各部分 token 计数
    system_tokens = count_tokens(system_prompt)
    artifacts_tokens = count_tokens(artifacts_context)
    docs_tokens = count_tokens(uploaded_docs_context)

    # 工具 schema 估算：5 个工具，每个约 300-500 token
    tools_tokens = 2500

    # 消息 token 数：遍历构建好的 LangChain 消息
    messages_tokens = 0
    for msg in messages_to_send:
        content = getattr(msg, 'content', '') or ''
        messages_tokens += count_tokens(content)
        # tool_calls 的 args 也占 token
        if hasattr(msg, 'tool_calls') and msg.tool_calls:
            for tc in msg.tool_calls:
                args = tc.get('args', {}) if isinstance(tc, dict) else getattr(tc, 'args', {})
                if isinstance(args, dict):
                    import json
                    messages_tokens += count_tokens(json.dumps(args, ensure_ascii=False))
                messages_tokens += count_tokens(tc.get('name', '') if isinstance(tc, dict) else getattr(tc, 'name', ''))

    total = system_tokens + artifacts_tokens + docs_tokens + tools_tokens + messages_tokens
    window_size = settings.CONTEXT_WINDOW_SIZE
    usage_ratio = total / window_size if window_size > 0 else 0

    return {
        "total": total,
        "window_size": window_size,
        "usage_ratio": round(usage_ratio, 4),
        "breakdown": {
            "system_prompt": system_tokens,
            "artifacts": artifacts_tokens,
            "tools": tools_tokens,
            "messages": messages_tokens,
            "uploaded_docs": docs_tokens,
        },
        "compressed": False,
    }


def format_tokens(n: int) -> str:
    """格式化 token 数为可读字符串（如 1500 → '1.5k'，12000 → '1.2万'）"""
    if n >= 10000:
        return f"{n / 10000:.1f}万"
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)
