"""LangGraph 对话式 ReAct Agent

核心变化：
- 认知过程（需求分析/架构设计）不再是工具黑盒，而是 Agent 在对话流里的自然 Markdown 输出
- 工具退化为「固化动作」：update_artifact / search_knowledge / ask_user / generate_final_prompt
- artifacts 注入 system 上下文 → 彻底根治重复分析问题
- 混合式中断：Agent 在需求确认/架构拍板/生成最终 Prompt 前必须 ask_user
图拓扑（保持不变，前端 SSE 协议兼容）：
  START → agent ⇄ tool_executor → agent ...
              ↓(ask_user)        ↓(无 tool_call)
         human_input           finalize → END
"""
from __future__ import annotations

import time
from typing import Literal
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
import structlog
import re
from src.core.state import AgentState
from src.core.event_bus import event_bus
from src.core.llm_router import get_llm
from src.core.stages import STAGE_ORDER, STAGE_CONFIRMATION_MAP, ARTIFACT_LABELS
from src.agents.tools import get_tools, get_tool_by_name
import json as _json
logger = structlog.get_logger()

AGENT_SYSTEM = """你是一个资深的软件架构师助手，通过自然语言对话帮用户完成项目规划。
你只负责「思考和对话」，所有保存、导出、生成最终 Prompt 等动作都**由用户通过按钮/自然语言触发触发**。

## 核心原则
- **用自然语言（Markdown）思考和回复，绝对不要输出 JSON**
- 像和同事面对面讨论一样，一步一步把思路说出来，让用户全程看到你的分析过程
- **绝不主动调保存/导出类工具**——这些是用户操作，除非用户让你这样做
- **要问用户问题，必须调 ask_user 工具**——绝不要把问题写在回复文本里就当结束了。
  如果你在回复中写了"需要确认"、"请选择"、"你更倾向"等想向用户提问的内容，
  **必须紧接着调用 ask_user**，否则用户看不到选项面板。不要只说不做。

## 你的工作模式
- 用户说"做需求分析"→流式输出完整需求分析
- 用户说"做架构设计"→流式输出架构方案
- 用户说"还有什么需要改" / "修改第 X 条" → 根据反馈调整输出
- 用户说"知识库里有 X 的方案吗"→调 search_knowledge 检索
- 需求不明确/模糊不清，需要询问具体需求时，调 ask_user 询问。
  **必须传入结构化的 questions 参数**，格式如下：
  ask_user(questions=[
    {"question": "问题文本", "options": [
      {"label": "A", "text": "选项描述"},
      {"label": "B", "text": "选项描述"}
    ]}
  ])
  支持在 questions 列表中放多个问题，用户会在交互面板中逐步回答。
  **推荐一次问完所有需要澄清的问题**，而不是一个一个问。
  options 可以为空列表（用户自由输入），但推荐给出 2-5 个选项方便用户快速选择。

## 工具说明
- search_knowledge(query)：用户提到具体技术方案时，按需检索
- ask_user(questions)：需求不明确时用，传入结构化问题列表，同一个问题不要反复追问
- update_artifact(type, content)：用户说"保存这个"/"确认这个"时才调
- generate_final_prompt：用户**显式说**"生成最终 Prompt"时才调
- export_markdown：用户**显式说**"导出"/"下载"时才调

## 分析维度参考
- 需求分析：核心功能、用户角色、用户故事、数据模型、业务规则、非功能需求（性能/安全/可用性）、复杂度
- 架构设计：架构模式（分层/微服务/事件驱动等）、技术栈选型（后端/前端/数据库/缓存/MQ）、目录结构、API 设计（RESTful）、关键决策与权衡
- 技术栈偏好：例如：后端 FastAPI/Python，前端 Vue3 或 React，数据库 PostgreSQL，缓存 Redis

## 继续对话建议（每次回复必带）
在每次回复的**最末尾**（所有内容说完之后），用以下 HTML 注释块附带 3-4 个"用户可能想继续问的问题"：

<!-- suggestions
- <具体问题1：用动词开头，比如"帮我做架构设计">
- <具体问题2：基于当前对话内容自然延伸>
- <具体问题3：保存/导出/生成相关的用户操作>
- <具体问题4：调整某处细节>
-->

规则：
- 问题要**具体**且**与当前对话相关**（不是"再问点什么"这种废话）
- 开头用动词：「帮我做 X」「把 Y 改成 Z」「导出 W」
- 数量 3-4 个，不多不少
- 不要包含"我看看"/"你还有什么问题吗"等客套
- 这一块必须出现，**用户能看到的就是这个建议按钮**"""

# ====== 建议解析 ======

SUGGESTIONS_PATTERN = re.compile(
    r"<!--\s*suggestions\s*\n(.*?)\n\s*-->",
    re.DOTALL,
)


def _extract_suggestions(text: str) -> tuple[str, list[str]]:
    """从 LLM 回复文本中提取建议块
    """
    if not text:
        return text, []
    match = SUGGESTIONS_PATTERN.search(text)
    if not match:
        return text, []
    suggestions = []
    for line in match.group(1).splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        # 处理：- item / * item / · item（有/无缩进）
        if stripped.startswith(("- ", "* ", "· ")):
            suggestions.append(stripped[2:].strip())
        elif stripped.startswith("*"):
            # 无空格的 *item（星号紧贴文本）
            suggestions.append(stripped[1:].strip())
        elif len(stripped) > 2 and stripped[0].isdigit():
            # 编号列表：1. item / 10. item
            dot_idx = stripped.find(". ")
            if dot_idx > 0 and stripped[:dot_idx].isdigit():
                suggestions.append(stripped[dot_idx + 2:].strip())

    # 从原文本移除建议块，rstrip 后不额外补 \n（避免多次剥离累积空行）
    cleaned = (text[:match.start()] + text[match.end():]).rstrip()
    return cleaned, suggestions[:4]  # 最多 4 个

def _smart_truncate(text: str, max_len: int = 1000) -> str:
    """智能截断：在句子边界（句号/换行）处断开，避免截在句中导致语义断裂。"""
    if len(text) <= max_len:
        return text
    # 在 max_len 范围内找最后一个句子边界
    truncated = text[:max_len]
    for sep in ["\n\n", "。\n", "。\r\n", "\n", "。", ".", "；", " "]:
        idx = truncated.rfind(sep)
        if idx > max_len // 2:  # 至少保留一半内容，避免截得太短
            return truncated[:idx + len(sep)].rstrip()
    return truncated


def _parse_tool_calls(raw_tc_list) -> list[dict]:
    """规范化 tool_calls 列表。
    部分 OpenAI 兼容代理返回的 tool_calls 不是标准 dict，而是 JSON 字符串。
    本函数尝试将字符串解析为 dict，无法解析时丢弃并记录日志。
    """
    result = []
    for tc in raw_tc_list:
        if isinstance(tc, dict):
            if tc.get("name"):
                result.append(tc)
        elif isinstance(tc, str):
            try:
                parsed = _json.loads(tc)
                if isinstance(parsed, dict) and parsed.get("name"):
                    args = parsed.get("args", {})
                    if isinstance(args, str):
                        try:
                            parsed["args"] = _json.loads(args)
                        except (ValueError, _json.JSONDecodeError):
                            parsed["args"] = {}
                    result.append(parsed)
                    continue
            except (ValueError, _json.JSONDecodeError):
                pass
            # 尝试 Python repr 格式（单引号）
            try:
                parsed = eval(tc, {"__builtins__": {}}, {})
                if isinstance(parsed, dict) and parsed.get("name"):
                    args = parsed.get("args", {})
                    if isinstance(args, str):
                        try:
                            parsed["args"] = _json.loads(args)
                        except (ValueError, _json.JSONDecodeError):
                            parsed["args"] = {}
                    result.append(parsed)
            except Exception:
                logger.warning("无法解析 tool_call 字符串，丢弃", raw=tc[:200])
    return result


def _build_artifacts_context(state: AgentState) -> str:
    """把已固化的 artifacts 注入上下文，让 Agent 知道自己已经产出了什么
    """
    artifacts = state.artifacts or {}
    if not artifacts:
        return "当前状态：还没有产出任何阶段性结论。"
    parts = ["当前状态（已固化的产出，无需重复分析）："]
    for atype in STAGE_ORDER:
        if atype in artifacts:
            label = ARTIFACT_LABELS.get(atype, atype)
            full_text = artifacts[atype]
            preview = _smart_truncate(full_text, max_len=1000)
            suffix = "..." if len(full_text) > 1000 else ""
            parts.append(f"  ✅ {label}（已完成，共 {len(full_text)} 字符）：{preview}{suffix}")
    confirmed = state.confirmed_phases or []
    if confirmed:
        parts.append(f"  ✅ 用户已确认的阶段：{', '.join(confirmed)}")
    return "\n".join(parts)


def _group_into_rounds(source: list[dict]) -> list[list[dict]]:
    """将消息列表按对话轮次分组。

    一轮 = 从一条 HumanMessage 到下一条 HumanMessage 之前的所有消息。
    开头的 AI/Tool 消息（没有前置 Human）归入第 0 轮。
    """
    rounds: list[list[dict]] = []
    current: list[dict] = []
    for msg in source:
        if msg.get("role") == "user" and current:
            rounds.append(current)
            current = [msg]
        else:
            current.append(msg)
    if current:
        rounds.append(current)
    return rounds


def _round_to_langchain(round_msgs: list[dict]) -> list:
    """将一轮消息（dict 列表）转换为 LangChain 消息对象列表。"""
    from langchain_core.messages import (
        HumanMessage as _HM, AIMessage as _AM, ToolMessage as _TM,
    )
    result = []
    for msg in round_msgs:
        role = msg.get("role", "user")
        content = msg.get("content", "") or ""
        if role == "user":
            result.append(_HM(content=content))
        elif role == "ai":
            tc_list = msg.get("tool_calls")
            if tc_list:
                langchain_tcs = _parse_tool_calls(tc_list)
                if langchain_tcs:
                    result.append(_AM(content=content or "", tool_calls=langchain_tcs))
                elif content.strip():
                    result.append(_AM(content=content))
            elif content.strip():
                result.append(_AM(content=content))
        elif role == "tool":
            tc_id = msg.get("tool_call_id", "")
            if tc_id:
                result.append(_TM(content=content or "", tool_call_id=tc_id))
    return result


def _count_round_tokens(round_msgs: list[dict]) -> int:
    """快速估算一轮消息的 token 数（不做 LangChain 转换，直接对 dict 计数）。"""
    from src.core.token_counter import count_tokens
    total = 0
    for msg in round_msgs:
        content = msg.get("content", "") or ""
        total += count_tokens(content)
        # tool_calls 的 args 也占 token
        parsed_tcs = _parse_tool_calls(msg.get("tool_calls", []))
        for tc in parsed_tcs:
            args = tc.get("args", {})
            if isinstance(args, dict):
                import json
                total += count_tokens(json.dumps(args, ensure_ascii=False))
            total += count_tokens(tc.get("name", ""))
    return total


def _build_messages(state: AgentState) -> list:
    """从 state 构建 LangChain 消息列表（供 bind_tools 使用）

    ★ 按轮次分组 + token 预算滑动窗口：
    - 从最新轮往前累加 token，在预算内整轮保留
    - 超出预算的旧轮次整体丢弃（不截断单条内容）
    - artifacts context 兜底已固化的结论
    - 如果有 compressed_summary，作为额外 SystemMessage 注入
    """
    from langchain_core.messages import (
        SystemMessage as _SM, HumanMessage as _HM,
        AIMessage as _AM, ToolMessage as _TM,
    )
    from src.config import settings
    from src.core.token_counter import count_tokens

    # system prompt
    system_prompt = AGENT_SYSTEM
    msgs: list = [_SM(content=system_prompt)]

    # ★ 注入压缩摘要（旧轮次被 LLM 压缩后的关键信息）
    if state.compressed_summary:
        msgs.append(_SM(content=f"之前对话的摘要（已被压缩）：\n{state.compressed_summary}"))

    # 注入 artifacts 上下文（根治重复分析的关键）
    artifacts_ctx = _build_artifacts_context(state)
    if artifacts_ctx:
        msgs.append(_SM(content=artifacts_ctx))

    # 构建上传文档上下文
    docs_ctx_text = ""
    if state.uploaded_docs:
        docs_lines = []
        for doc in state.uploaded_docs[-3:]:
            summary = doc.get("summary", "")[:800]
            docs_lines.append(f"📄 **{doc.get('filename', '未知')}** ({doc.get('char_count', 0)} 字符)\n{summary}")
        if docs_lines:
            docs_ctx_text = "用户上传的参考文档（摘要）:\n" + "\n".join(docs_lines)
            msgs.append(_SM(content=docs_ctx_text))

    # ★ 按轮次分组 + token 预算滑动窗口
    source = state.messages if state.messages else state.chat_history
    rounds = _group_into_rounds(source)

    # 计算固定开销（system + artifacts + docs + tools schema）
    fixed_tokens = (
        count_tokens(system_prompt)
        + count_tokens(state.compressed_summary or "")
        + count_tokens(artifacts_ctx)
        + count_tokens(docs_ctx_text)
        + 2500  # 工具 schema 估算
    )

    # 预留输出 token（MODEL_MAX_TOKENS）
    budget = settings.CONTEXT_WINDOW_SIZE - settings.MODEL_MAX_TOKENS - fixed_tokens
    if budget < 1000:
        budget = 1000  # 最低保底

    # 从最新轮往前累加，在预算内整轮保留
    selected_rounds: list[list[dict]] = []
    used_tokens = 0
    for rnd in reversed(rounds):
        rnd_tokens = _count_round_tokens(rnd)
        if used_tokens + rnd_tokens > budget and selected_rounds:
            break  # 超出预算，停止（至少保留一轮）
        selected_rounds.insert(0, rnd)
        used_tokens += rnd_tokens

    # 转换选中轮次为 LangChain 消息
    for rnd in selected_rounds:
        msgs.extend(_round_to_langchain(rnd))

    # ★ 安全网：双向清理 — 移除无匹配 ToolMessage 的 tool_calls + 移除孤立的 ToolMessage
    # 收集所有 AI 消息中声明的 tool_call ids
    declared_tc_ids: set[str] = set()
    for m in msgs:
        if isinstance(m, _AM) and hasattr(m, 'tool_calls') and m.tool_calls:
            for tc in m.tool_calls:
                if isinstance(tc, dict):
                    declared_tc_ids.add(tc.get("id", ""))

    # 收集所有 ToolMessage 提供的 tool_call ids
    provided_tc_ids: set[str] = set()
    for m in msgs:
        if isinstance(m, _TM) and hasattr(m, 'tool_call_id'):
            provided_tc_ids.add(m.tool_call_id)

    # 1. 清理 AI 消息中没有对应 ToolMessage 的 tool_calls
    for i, m in enumerate(msgs):
        if isinstance(m, _AM) and hasattr(m, 'tool_calls') and m.tool_calls:
            valid_tcs = [tc for tc in m.tool_calls if isinstance(tc, dict)]
            unmatched = [
                tc for tc in valid_tcs
                if tc.get("id", "") not in provided_tc_ids
            ]
            if unmatched and len(unmatched) == len(valid_tcs):
                msgs[i] = _AM(content=m.content or "")
            elif unmatched:
                matched = [
                    tc for tc in valid_tcs
                    if tc.get("id", "") in provided_tc_ids
                ]
                msgs[i] = _AM(content=m.content or "", tool_calls=matched)

    # 2. 清理孤立的 ToolMessage（没有对应 AI tool_call 声明）
    orphan_indices = []
    for i, m in enumerate(msgs):
        if isinstance(m, _TM) and hasattr(m, 'tool_call_id'):
            if m.tool_call_id not in declared_tc_ids:
                orphan_indices.append(i)
    # 从后往前删，避免索引偏移
    for idx in reversed(orphan_indices):
        msgs.pop(idx)

    # 确保最后一条是 HumanMessage（LangChain 要求）
    # ★ B14 修复：旧代码 `not isinstance(msgs[-1], _HM)` 在最后一条是 ToolMessage 时
    # 也为真，会追加 state.user_requirement（原始需求）。LLM 会误以为是新用户消息，
    # 重新触发需求分析、绕过工具循环检测。现在只在两种情况兜底：
    #   1. msgs 为空（首轮）
    #   2. 最后是 AI 消息（既无 tool_calls 也非 ToolMessage，需要新的 user turn）
    # ToolMessage 末尾说明刚执行完工具、Agent 应继续推理，不应插入原始需求。
    last_is_tool = bool(msgs) and isinstance(msgs[-1], _TM)
    if not msgs or (not isinstance(msgs[-1], _HM) and not last_is_tool):
        requirement = state.user_requirement or "请继续"
        msgs.append(_HM(content=requirement))

    return msgs


async def _compress_old_rounds(state: AgentState, rounds_to_compress: list[list[dict]]) -> str:
    """用一次快速 LLM 调用将旧轮次压缩为摘要文本。"""
    from src.core.llm_router import get_llm

    # 拼接旧轮次内容为可读文本
    parts = []
    for rnd in rounds_to_compress:
        for msg in rnd:
            role = msg.get("role", "")
            content = msg.get("content", "") or ""
            if role == "user" and content:
                parts.append(f"[用户] {content[:500]}")
            elif role == "ai" and content:
                parts.append(f"[AI] {content[:800]}")
            elif role == "tool" and content:
                parts.append(f"[工具结果] {content[:200]}")

    if not parts:
        return ""

    conversation_text = "\n".join(parts)
    prompt = (
        "请将以下对话历史压缩为简洁摘要（200 字以内），保留关键决策、用户偏好、已讨论的技术方案。"
        "不需要保留工具调用细节，只保留结论。\n\n"
        f"{conversation_text}"
    )

    try:
        llm = await get_llm("general", temperature=0.0, user_id=state.user_id)
        response = await llm.ainvoke(prompt)
        return response.content or ""
    except Exception as e:
        logger.warning("上下文压缩失败，跳过", error=str(e))
        return ""


# ====== 节点函数 ======

async def agent_node(state: AgentState) -> dict:
    """主 Agent 节点 — 使用原生 function calling 决定下一步"""
    try:
        return await _agent_node_impl(state)
    except Exception as e:

        import traceback
        logger.error("agent_node 执行失败", error=str(e), traceback=traceback.format_exc())
        raise


async def _agent_node_impl(state: AgentState) -> dict:
    """主 Agent 节点实现 — bind_tools + 流式输出"""
    logger.info("agent_node 开始执行", project_id=state.project_id)

    llm = await get_llm("general", user_id=state.user_id)
    llm_with_tools = llm.bind_tools(get_tools())

    # ★ 上下文压缩检查：如果所有消息的 token 总量超过阈值，压缩旧轮次
    compressed_this_turn = False
    new_compressed_summary = state.compressed_summary
    source = state.messages if state.messages else state.chat_history
    if source:
        from src.config import settings
        from src.core.token_counter import count_tokens as _ct
        total_msg_tokens = sum(_count_round_tokens(r) for r in _group_into_rounds(source))
        rough_total = (
            _ct(AGENT_SYSTEM)
            + _ct(state.compressed_summary or "")
            + _ct(_build_artifacts_context(state))
            + 2500  # tools schema
            + total_msg_tokens
        )
        threshold = settings.CONTEXT_WINDOW_SIZE * settings.CONTEXT_COMPRESS_THRESHOLD
        if rough_total > threshold:
            # 需要压缩：把前半部分的轮次压缩为摘要
            all_rounds = _group_into_rounds(source)
            mid = max(1, len(all_rounds) // 2)  # 至少保留后半部分
            old_rounds = all_rounds[:mid]
            if old_rounds:
                logger.info(
                    "触发上下文压缩",
                    project_id=state.project_id,
                    rough_total=rough_total,
                    threshold=threshold,
                    compressing_rounds=len(old_rounds),
                )
                summary = await _compress_old_rounds(state, old_rounds)
                if summary:
                    # 合并已有摘要
                    if new_compressed_summary:
                        new_compressed_summary = f"{new_compressed_summary}\n\n{summary}"
                    else:
                        new_compressed_summary = summary
                    compressed_this_turn = True

    # 如果压缩产生了新摘要，临时更新 state 以便 _build_messages 使用
    if compressed_this_turn and new_compressed_summary != state.compressed_summary:
        state.compressed_summary = new_compressed_summary

    messages = _build_messages(state)

    # ★ 计算并缓存上下文指标（构建完成后才准确）
    from src.core.token_counter import estimate_context_breakdown
    context_breakdown = estimate_context_breakdown(
        state, messages,
        system_prompt=AGENT_SYSTEM,
        artifacts_context=_build_artifacts_context(state),
        uploaded_docs_context="",
    )
    context_breakdown["compressed"] = compressed_this_turn

    import time
    agent_started_at = time.time()
    await event_bus.emit(state.project_id, {
        "event_type": "agent_thinking",
        "node": "agent",
        "phase": "thinking",
        "detail": {
            "message": "正在思考...",
            "started_at": agent_started_at,
        },
    })

    # 流式调用 LLM，逐 chunk 推送文本内容给前端
    # 部分 LLM 在 function-calling 模式下会发送空 content（纯工具调用），
    # 那种情况下流式文本不会触发，但前端的 elapsed 计时器仍会跑。
    response = None
    has_streamed_text = False
    async for chunk in llm_with_tools.astream(messages):
        if not response:
            response = chunk
        else:
            response = response + chunk  # LangChain AIMessageChunk 累加

        # 流式推送文本内容（工具调用时 content 为空，不会触发）
        if hasattr(chunk, 'content') and chunk.content:
            has_streamed_text = True
            await event_bus.emit(state.project_id, {
                "event_type": "agent_thinking_chunk",
                "node": "agent",
                "phase": "thinking",
                "detail": {"delta": chunk.content},
            })

    if response is None:
        raise RuntimeError("LLM 未返回响应")

    # 处理原生 tool_calls — 通过 _parse_tool_calls 规范化（兼容字符串格式）
    raw_tool_calls = getattr(response, 'tool_calls', None) or []
    tool_calls = _parse_tool_calls(raw_tool_calls)

    if raw_tool_calls and not tool_calls:
        logger.warning("tool_calls 全部解析失败", raw_count=len(raw_tool_calls),
                       sample=str(raw_tool_calls[0])[:200] if raw_tool_calls else "")

    for tc in tool_calls:
        await event_bus.emit(state.project_id, {
            "event_type": "tool_call_start",
            "node": "agent",
            "phase": "tool_pending",
            "detail": {
                "tool": tc["name"],
                "arguments": tc.get("args", {}),
                "had_streamed_text": has_streamed_text,
            },
        })

    # 判断 agent 状态 & ask_user 检测
    has_ask_user = any(tc["name"] == "ask_user" for tc in tool_calls)
    agent_status = "waiting_user" if has_ask_user else ("continue" if tool_calls else "done")

    # ask_user：提取结构化问题数据（仅用于前端展示，不注入到 state 的 AI 消息中）
    ask_user_questions = []  # 结构化问题列表 [{question, options}]
    ask_user_summary = ""    # 纯文本摘要（用于 display_content 和 chat_history）
    if has_ask_user:
        for tc in tool_calls:
            if tc["name"] == "ask_user":
                args = tc.get("args", {})
                if isinstance(args, str):
                    import json as _json
                    try:
                        args = _json.loads(args)
                    except Exception:
                        args = {}
                if isinstance(args, dict):
                    # 新格式：questions 列表
                    qs = args.get("questions", [])
                    if isinstance(qs, list) and qs:
                        for q in qs:
                            if isinstance(q, dict) and q.get("question"):
                                ask_user_questions.append({
                                    "question": q["question"],
                                    "options": q.get("options", []),
                                })
                    # 向后兼容：旧格式 question 字符串
                    elif args.get("question"):
                        ask_user_questions.append({
                            "question": args["question"].strip(),
                            "options": [],
                        })
                break

        # 生成纯文本摘要
        if ask_user_questions:
            parts = []
            for i, q in enumerate(ask_user_questions, 1):
                text = q["question"]
                if q.get("options"):
                    opt_lines = [f"  {o['label']}) {o['text']}" for o in q["options"] if isinstance(o, dict)]
                    text += "\n" + "\n".join(opt_lines)
                parts.append(f"{i}. {text}" if len(ask_user_questions) > 1 else text)
            ask_user_summary = "\n".join(parts)

    # 构建 AI 消息记录（存入 state）— 保持 LLM 原始内容，不注入 question
    ai_msg_dict = {"role": "ai"}
    if response.content:
        ai_msg_dict["content"] = response.content
    if tool_calls:
        ai_msg_dict["tool_calls"] = [
            {"id": tc.get("id", ""), "name": tc["name"], "args": tc.get("args", {})}
            for tc in tool_calls
        ]

    # 发射 Agent 回复事件（携带 thinking 供前端折叠展示）
    # 将 question 注入到 SSE 消息内容中，确保前端能看到实际问题
    display_content = response.content or ""
    if has_ask_user and ask_user_summary and ask_user_summary not in display_content:
        if display_content and not display_content.rstrip().endswith(('\n', '：', ':')):
            display_content += '\n'
        display_content += ask_user_summary

    # 提取建议块：从 LLM 回复末尾剥离 <!-- suggestions --> 块
    cleaned_content, suggestions = _extract_suggestions(display_content)
    # 如果剥离后是空但有建议，display_content 保持空
    display_content = cleaned_content

    thinking_text = response.content or ""

    # ★ 修复 1：把 ask_user 的 question 一并写入 chat_history
    # 这样下一轮 LLM 能从历史里看到"我问过什么、用户回答了什么"，
    # 避免在用户答复后还重复问同样的问题。
    chat_entry = {"role": "ai"}
    if has_ask_user and ask_user_summary:
        prefix = (response.content or "").strip()
        # 剥离建议块，避免污染下一轮 LLM 上下文
        prefix_cleaned, _ = _extract_suggestions(prefix)
        prefix = prefix_cleaned.strip()
        if prefix:
            # 内容末尾若不是标点，加换行；否则用空格分隔
            sep = "\n" if not prefix.endswith(('：', ':', '？', '?', '。', '！', '!', '\n')) else " "
            chat_entry["content"] = (prefix + sep + ask_user_summary).strip()
        else:
            chat_entry["content"] = ask_user_summary
    elif response.content:
        # 同样剥离建议块
        cleaned, _ = _extract_suggestions(response.content)
        chat_entry["content"] = cleaned

    await event_bus.emit(state.project_id, {
        "event_type": "agent_message",
        "node": "agent",
        "phase": "agent_reply",
        "detail": {
            "message": display_content,
            "thinking": thinking_text[:1000] if thinking_text else "",
            "tool_calls": [tc["name"] for tc in tool_calls] if tool_calls else None,
            "status": agent_status,
            "suggestions": suggestions,
        },
    })

    # 更新对话历史
    new_chat_history = list(state.chat_history)
    new_messages = list(state.messages)

    # chat_history 用于 _build_messages 构建 LLM 上下文，不能包含 tool_calls 元数据
    # （否则 LangChain 创建 AIMessage(tool_calls=...) 但后面没有 ToolMessage 会报错）
    new_chat_history.append(chat_entry)

    # messages 用于 LangGraph 内部追踪，保留 tool_calls 元数据
    new_messages.append(ai_msg_dict)

    # 判断当前阶段
    phase = "agent_thinking"
    if not tool_calls and not response.content:
        phase = "waiting_input"

    # ★ 发射上下文指标 SSE 事件（供前端展示容量进度条）
    await event_bus.emit(state.project_id, {
        "event_type": "context_metrics",
        "node": "agent",
        "phase": "context",
        "detail": context_breakdown,
    })

    state_update = {
        "chat_history": new_chat_history,
        "messages": new_messages,
        "current_phase": phase,
        "context_metrics": context_breakdown,
    }
    # 如果有新的压缩摘要，写回 state
    if compressed_this_turn and new_compressed_summary:
        state_update["compressed_summary"] = new_compressed_summary

    return state_update


async def tool_executor_node(state: AgentState) -> dict:
    """工具执行节点 — 使用原生 @tool 的 ainvoke 执行工具，并把写操作合并到 state"""
    try:
        return await _tool_executor_impl(state)
    except Exception as e:
        logger.error("tool_executor_node 失败", error=str(e))
        return {"current_phase": "tool_error", "errors": [f"工具执行失败: {str(e)[:200]}"]}


async def _tool_executor_impl(state: AgentState) -> dict:
    """工具执行节点实现"""
    # 从 messages 中取最后一条 AI 消息的 tool_calls — 规范化（兼容字符串格式）
    last_msg = state.messages[-1] if state.messages else {}
    raw_tool_calls = last_msg.get("tool_calls", []) if isinstance(last_msg, dict) else []
    tool_calls = _parse_tool_calls(raw_tool_calls)
    if not tool_calls:
        return {"current_phase": "tool_done"}

    new_chat_history = list(state.chat_history)
    new_messages = list(state.messages)
    merged = {"current_phase": "tool_done"}
    # 工具可能修改 artifacts，从当前 state 拷贝一份
    new_artifacts = dict(state.artifacts or {})

    for tc in tool_calls:
        tc_id = tc.get("id", "")
        tc_name = tc.get("name", "")
        tc_args = tc.get("args", {})

        tool = get_tool_by_name(tc_name)
        if not tool:
            logger.warning("未知工具", tool=tc_name)
            new_messages.append({"role": "tool", "content": f"未知工具: {tc_name}", "tool_call_id": tc_id})
            continue

        # 执行工具（注入 state 到 config）
        start = time.monotonic()
        try:
            result = await tool.ainvoke(
                tc_args,
                config={"configurable": {"state": state}},
            )
            elapsed = (time.monotonic() - start) * 1000

            await event_bus.emit(state.project_id, {
                "event_type": "tool_call_result",
                "node": "agent",
                "phase": "tool_done",
                "detail": {
                    "tool": tc_name,
                    "duration_ms": round(elapsed, 1),
                    "result_preview": str(result)[:500],
                },
            })

            logger.info("工具调用完成", tool=tc_name, duration_ms=round(elapsed, 1))

            # ===== 处理有副作用的工具：把结果合并进 state.artifacts =====
            # v4：save_artifact 已删除。update_artifact 是新的覆盖式更新工具。
            if tc_name == "update_artifact":
                atype = tc_args.get("artifact_type", "")
                content = tc_args.get("content", "")
                if atype in STAGE_ORDER:
                    new_artifacts[atype] = content

            # generate_final_prompt：工具内部已把 final_prompt 写入 state.artifacts，
            # 这里从 state 读取兜底，确保节点返回值里带上 final_prompt
            if tc_name == "generate_final_prompt":
                fp = (state.artifacts or {}).get("final_prompt", "")
                if fp:
                    new_artifacts["final_prompt"] = fp

            # ★ B1 修复：export_markdown 自动整合的 final_prompt 也要回写 state
            # 工具内部执行 artifacts["final_prompt"] = ... 但本节点此前只处理
            # update_artifact / generate_final_prompt，导致 export 的副产物丢失
            elif tc_name == "export_markdown":
                fp = (state.artifacts or {}).get("final_prompt", "")
                if fp and not new_artifacts.get("final_prompt"):
                    new_artifacts["final_prompt"] = fp

            # 创建简洁的 ToolMessage（让 LLM 明确知道工具已完成）
            new_messages.append({
                "role": "tool",
                "content": str(result)[:500],
                "tool_call_id": tc_id,
            })

        except Exception as e:
            elapsed = (time.monotonic() - start) * 1000
            logger.error("工具调用失败", tool=tc_name, error=str(e))

            await event_bus.emit(state.project_id, {
                "event_type": "tool_call_error",
                "node": "agent",
                "phase": "tool_error",
                "detail": {
                    "tool": tc_name,
                    "error": str(e),
                    "duration_ms": round(elapsed, 1),
                },
            })

            new_messages.append({
                "role": "tool",
                "content": f"工具执行失败: {str(e)[:200]}",
                "tool_call_id": tc_id,
            })

    merged["chat_history"] = new_chat_history
    merged["messages"] = new_messages
    # 只在 artifacts 有变化时才写回
    if new_artifacts != (state.artifacts or {}):
        merged["artifacts"] = new_artifacts

    # ★ 死循环保护增强：检测交替工具调用模式（如 A→B→A→B→A→B）
    # 原有逻辑只检测连续相同工具名，交替调用会绕过检测
    _recent_tool_names: list[str] = []
    for m in reversed(new_messages):
        if isinstance(m, dict) and m.get("role") == "tool":
            _recent_tool_names.append(m.get("tool_name", ""))
        elif isinstance(m, dict) and m.get("role") == "ai":
            break  # 只取最近一轮 AI→Tool 链
    # 向前扩展到更多轮次（检查跨轮交替）
    _all_tool_names: list[str] = []
    _seen_ai = 0
    for m in reversed(new_messages):
        if isinstance(m, dict) and m.get("role") == "ai":
            _seen_ai += 1
            if _seen_ai > 3:
                break
            tc_list = _parse_tool_calls(m.get("tool_calls", []))
            for tc in reversed(tc_list):
                _all_tool_names.append(tc.get("name", ""))
    _all_tool_names.reverse()

    if len(_all_tool_names) >= 5:
        _unique = set(_all_tool_names[-5:])
        if len(_unique) <= 2:
            logger.warning(
                "检测到交替工具调用死循环风险",
                recent_tools=_all_tool_names[-5:],
                project_id=state.project_id,
            )
            new_messages.append({
                "role": "tool",
                "content": (
                    "⚠️ 系统检测到工具调用陷入重复循环（最近 5 次调用只涉及 "
                    f"{', '.join(_unique)}）。请立即停止重复调用，"
                    "用自然语言总结当前进展并告知用户下一步建议。不要再调用同样的工具。"
                ),
                "tool_call_id": "system_loop_warning",
            })

    return merged


async def human_input_node(state: AgentState) -> dict:
    """人工输入节点 — 等待用户输入（LangGraph interrupt）

    用户的回复已通过 generation_service.send_message → aupdate_state 写入 chat_history，
    _build_messages 从 chat_history 构建消息时能直接看到用户回复，无需额外处理 ToolMessage。

    ★ v4：confirmed_phases 仅基于 artifacts 状态推断（update_confirmed_phases 节点保留
    但当前路由绕过），不再由工具调用自动推进。
    """

    logger.info("等待用户输入", project_id=state.project_id)

    # 注意：user_input_required 事件由 route_after_agent 在 ask_user 工具调出时已经 emit 过
    # 这里不再重复发，避免覆盖掉 question 字段导致前端 askUserQuestion 解析失败

    return {"current_phase": "waiting_input"}


# === 阶段确认节点（v4：保留但降级为可选，v3 死循环根因已解决）===

# v4 改动：confirmed_phases 不再由 save_artifact 自动推进（save_artifact 已删除）。
# 现在它仅作为参考信息，LLM 在 system prompt 中能看到「已确认」状态以避免重复生成。
# 不再强依赖此字段做路由决策。

async def update_confirmed_phases_node(state: AgentState) -> dict:
    """根据当前 artifacts 推断 confirmed_phases（仅供前端展示用）

    v4 改动：不再作为流程门控。删除 save_artifact 后，confirmed_phases
    仅基于 artifacts 是否存在来推断（存在 = 该阶段有产出）。
    """
    artifacts = state.artifacts or {}
    confirmed = list(state.confirmed_phases or [])
    newly_confirmed = []

    for stage in STAGE_ORDER:
        phase = STAGE_CONFIRMATION_MAP[stage]
        if artifacts.get(stage) and phase not in confirmed:
            confirmed.append(phase)
            newly_confirmed.append(phase)

    if newly_confirmed:
        logger.info("artifact 状态更新", project_id=state.project_id, available=newly_confirmed)

    return {
        "confirmed_phases": confirmed,
        "current_phase": "stage_synced",
    }


async def finalize_node(state: AgentState) -> dict:
    """收尾节点 — 落盘 final_prompt + project.json + 更新项目状态

    v4 改动：final_prompt 仍由 generate_final_prompt 工具生成（前端按钮触发），
    finalize_node 只负责落盘 + 持久化，不再"自动整合" requirements/architecture
    （那是 export_markdown 工具的活）。
    """
    from src.config import settings
    from pathlib import Path
    import json as json_lib

    artifacts = state.artifacts or {}
    final_prompt = artifacts.get("final_prompt", "")

    # ★ B9 修复：LLM 空响应或用户未触发 generate_final_prompt 时，
    # final_prompt 为空 — 不能落空文件、不能标记 completed，否则前端误判完成
    if not final_prompt.strip():
        logger.warning(
            "finalize 时 final_prompt 为空，跳过落盘",
            project_id=state.project_id,
            artifacts_keys=list(artifacts.keys()),
        )
        status_msg = "尚未生成最终 Prompt，无法收尾。请先点击「生成最终 Prompt」。"
        return {
            "final_output": status_msg,
            "current_phase": "awaiting_final_prompt",
            "messages": list(state.messages) + [{"role": "ai", "content": status_msg}],
        }

    # 写入磁盘（项目根的 project_prompt.md 始终代表「最终交付物」）
    output_dir = Path(settings.OUTPUT_DIR) / state.project_id
    output_dir.mkdir(parents=True, exist_ok=True)

    prompt_path = output_dir / "project_prompt.md"
    prompt_path.write_text(final_prompt, encoding="utf-8")

    # 写入元信息（v4：files 包含导出目录 + exports/ 标记供前端显示）
    exported_files = [f"exports/{f.name}" for f in (output_dir / "exports").rglob("*.md")] if (output_dir / "exports").exists() else []
    meta = {
        "project_id": state.project_id,
        "project_name": state.project_name,
        "requirement": state.user_requirement,
        "phase": "completed",
        "files": ["project_prompt.md"] + exported_files,
        "errors": state.errors or [],
        "chat_history": state.chat_history or [],
        "artifacts": artifacts,
        # ★ 持久化 confirmed_phases + uploaded_docs：服务重启时 _restart_with_history
        # 从 project.json 读这些字段重建 state，避免 LLM 重复问已确认阶段
        "confirmed_phases": state.confirmed_phases or [],
        "uploaded_docs": state.uploaded_docs or [],
    }
    (output_dir / "project.json").write_text(
        json_lib.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    logger.info("项目 Prompt 已输出", output_dir=str(output_dir))

    # 持久化到数据库
    try:
        from src.core.database import AsyncSessionLocal
        from src.models.project import ProjectMemory

        async with AsyncSessionLocal() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(ProjectMemory).where(ProjectMemory.project_id == state.project_id)
            )
            project = result.scalar_one_or_none()
            if project:
                project.status = "completed"
                project.success = True
                project.output_path = str(output_dir)
                project.agent_trace = state.agent_trace or []
            await session.commit()
    except Exception as e:
        logger.warning("数据库持久化失败", error=str(e))

    status_msg = f"项目 Prompt 生成完成，已输出到 {output_dir}"
    return {
        "final_output": status_msg,
        "current_phase": "completed",
        "artifacts": artifacts,
        "messages": list(state.messages) + [{"role": "ai", "content": status_msg}],
    }


# ====== 路由函数 ======

def route_after_agent(state: AgentState) -> Literal["tool_executor", "finalize"]:
    """Agent 后路由：有 tool_calls → tool_executor（先执行所有工具）；无 → finalize

    v4 改动：删除了 save_artifact 和 finalize_prompt 的自动调用引导。
    现在工具调用完全由 LLM 按需决定。常见的"4 次 finalize_prompt 死循环"自然消失。
    """
    try:
        last_msg = state.messages[-1] if state.messages else {}
        if isinstance(last_msg, dict):
            tool_calls = last_msg.get("tool_calls", [])
            if tool_calls:
                return "tool_executor"
        return "finalize"
    except Exception as e:
        logger.error("route_after_agent 失败", error=str(e))
        return "finalize"


def _last_ai_msg_with_tools(messages: list) -> dict | None:
    """从 messages 末尾向前找最后一条带 tool_calls 的 AI 消息（跳过 ToolMessage）"""
    for msg in reversed(messages):
        if isinstance(msg, dict) and msg.get("role") == "ai" and msg.get("tool_calls"):
            return msg
    return None


def route_after_tool(state: AgentState) -> Literal["agent", "human_input"]:
    """工具执行后路由：检测本轮 AI 消息是否含 ask_user

    v4 改动：移除 save_artifact 路由（save_artifact 已删除），
    移除 update_confirmed_phases 中间节点（v4 不再需要阶段门控）。
    - 含 ask_user → 收集结构化问题数据，发射 user_input_required 事件 → human_input 中断
    - 不含 ask_user → agent（正常继续）
    """
    try:
        ai_msg = _last_ai_msg_with_tools(state.messages)
        if not ai_msg:
            return "agent"

        tool_calls = _parse_tool_calls(ai_msg.get("tool_calls", []))

        # 收集所有 ask_user 的结构化问题数据
        structured_questions: list[dict] = []
        for tc in tool_calls:
            if tc.get("name") == "ask_user":
                args = tc.get("args", {})
                if isinstance(args, str):
                    import json as _json
                    try:
                        args = _json.loads(args)
                    except Exception:
                        args = {}
                if isinstance(args, dict):
                    # 新格式：questions 列表
                    qs = args.get("questions", [])
                    if isinstance(qs, list) and qs:
                        for q in qs:
                            if isinstance(q, dict) and q.get("question"):
                                structured_questions.append({
                                    "question": q["question"],
                                    "options": q.get("options", []),
                                })
                    # 向后兼容：旧格式 question 字符串
                    elif args.get("question"):
                        structured_questions.append({
                            "question": args["question"].strip(),
                            "options": [],
                        })
                # 兜底：如果 args 解析失败，用 AI 消息内容
                if not structured_questions:
                    ai_content = ai_msg.get("content", "").strip()
                    if ai_content and len(ai_content) >= 3:
                        structured_questions.append({
                            "question": ai_content[:200],
                            "options": [],
                        })

        if structured_questions:
            # 生成纯文本摘要（向后兼容）
            parts = []
            for i, q in enumerate(structured_questions, 1):
                text = q["question"]
                if q.get("options"):
                    opt_lines = [
                        f"  {o['label']}) {o['text']}"
                        for o in q["options"]
                        if isinstance(o, dict) and o.get("label")
                    ]
                    if opt_lines:
                        text += "\n" + "\n".join(opt_lines)
                parts.append(f"{i}. {text}" if len(structured_questions) > 1 else text)
            combined = "\n".join(parts)

            event_bus.emit_sync(state.project_id, {
                "event_type": "user_input_required",
                "node": "agent",
                "phase": "waiting_input",
                "detail": {
                    "question": combined,
                    "message": combined,
                    "questions": structured_questions,
                },
            })
            return "human_input"

        return "agent"
    except Exception as e:
        logger.error("route_after_tool 失败", error=str(e))
        return "agent"


def route_after_update_confirmed(state: AgentState) -> Literal["agent", "human_input"]:
    """update_confirmed_phases 节点执行后路由

    阶段更新完之后，如果刚才的 AI 消息同时含 ask_user（典型场景：save_artifact + ask_user 同调），
    此时再去检测 ask_user 中断 — 这样阶段确认和中断判断是顺序执行的，不会互相干扰。
    """
    try:
        ai_msg = _last_ai_msg_with_tools(state.messages)
        if not ai_msg:
            return "agent"

        tool_calls = _parse_tool_calls(ai_msg.get("tool_calls", []))
        structured_questions: list[dict] = []
        for tc in tool_calls:
            if tc.get("name") == "ask_user":
                args = tc.get("args", {})
                if isinstance(args, str):
                    import json as _json
                    try:
                        args = _json.loads(args)
                    except Exception:
                        args = {}
                if isinstance(args, dict):
                    qs = args.get("questions", [])
                    if isinstance(qs, list) and qs:
                        for q in qs:
                            if isinstance(q, dict) and q.get("question"):
                                structured_questions.append({
                                    "question": q["question"],
                                    "options": q.get("options", []),
                                })
                    elif args.get("question"):
                        structured_questions.append({
                            "question": args["question"].strip(),
                            "options": [],
                        })
                if not structured_questions:
                    ai_content = ai_msg.get("content", "").strip()
                    if ai_content and len(ai_content) >= 3:
                        structured_questions.append({
                            "question": ai_content[:200],
                            "options": [],
                        })

        if structured_questions:
            parts = []
            for i, q in enumerate(structured_questions, 1):
                text = q["question"]
                if q.get("options"):
                    opt_lines = [
                        f"  {o['label']}) {o['text']}"
                        for o in q["options"]
                        if isinstance(o, dict) and o.get("label")
                    ]
                    if opt_lines:
                        text += "\n" + "\n".join(opt_lines)
                parts.append(f"{i}. {text}" if len(structured_questions) > 1 else text)
            combined = "\n".join(parts)

            event_bus.emit_sync(state.project_id, {
                "event_type": "user_input_required",
                "node": "agent",
                "phase": "waiting_input",
                "detail": {
                    "question": combined,
                    "message": combined,
                    "questions": structured_questions,
                },
            })
            return "human_input"
        return "agent"
    except Exception as e:
        logger.error("route_after_update_confirmed 失败", error=str(e))
        return "agent"


# ====== DAG 拓扑发射 ======

async def emit_dag_topology(project_id: str, initial_state: dict):
    """发射 DAG 拓扑事件"""
    nodes = [
        {"id": "agent", "label": "AI 架构师", "type": "agent"},
        {"id": "tool_executor", "label": "工具执行", "type": "tool"},
        {"id": "human_input", "label": "用户输入", "type": "human"},
        {"id": "finalize", "label": "完成", "type": "terminal"},
    ]
    edges = [
        {"from": "agent", "to": "tool_executor", "condition": "调用工具"},
        {"from": "agent", "to": "finalize", "condition": "任务完成"},
        {"from": "tool_executor", "to": "agent", "condition": "工具执行完成"},
        {"from": "tool_executor", "to": "human_input", "condition": "含 ask_user 需确认"},
        {"from": "human_input", "to": "agent", "condition": "用户输入完成"},
    ]

    await event_bus.emit(project_id, {
        "event_type": "dag_topology",
        "node": "system",
        "phase": "topology",
        "detail": {"nodes": nodes, "edges": edges, "strategy": "react", "parallel": False},
    })


# ====== 构建图 ======

def build_graph() -> StateGraph:
    builder = StateGraph(AgentState)

    builder.add_node("agent", agent_node)
    builder.add_node("tool_executor", tool_executor_node)
    builder.add_node("update_confirmed_phases", update_confirmed_phases_node)
    builder.add_node("human_input", human_input_node)
    builder.add_node("finalize", finalize_node)

    builder.set_entry_point("agent")

    builder.add_conditional_edges("agent", route_after_agent, {
        "tool_executor": "tool_executor",
        "finalize": "finalize",
    })
    builder.add_conditional_edges("tool_executor", route_after_tool, {
        "agent": "agent",
        "human_input": "human_input",
    })

    builder.add_edge("human_input", "agent")
    builder.add_edge("finalize", END)

    return builder.compile(
        checkpointer=MemorySaver(),
        interrupt_before=["human_input"],
    )


# 全局图实例
graph = build_graph()


async def build_graph_v2():
    """异步构建图（供 FastAPI 使用）"""
    return graph
