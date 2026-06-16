"""LangGraph 对话式 ReAct Agent（v3 重构）

核心变化（vs 旧版结构化流水线）：
- 认知过程（需求分析/架构设计）不再是工具黑盒，而是 Agent 在对话流里的自然 Markdown 输出
- 工具退化为「固化动作」：save_artifact / search_knowledge / ask_user / finalize_prompt
- artifacts 注入 system 上下文 → 彻底根治重复分析问题
- 混合式中断：Agent 在需求确认/架构拍板/生成最终 Prompt 前必须 ask_user

图拓扑（保持不变，前端 SSE 协议兼容）：
  START → agent ⇄ tool_executor → agent ...
              ↓(ask_user)        ↓(无 tool_call)
         human_input           finalize → END
"""
from __future__ import annotations
import json
from typing import Literal
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
import structlog

from src.core.state import AgentState
from src.core.event_bus import event_bus
from src.core.llm_router import get_llm
from src.agents.tools import get_tools, get_tool_by_name

logger = structlog.get_logger()


# ====== 主 Agent 系统提示（对话式架构师人设）======

AGENT_SYSTEM = """你是一个资深的软件架构师助手，通过自然语言对话帮用户完成「需求分析 → 架构设计 → 生成项目 Prompt」全过程。
你的最终产出是一段单一的、可读的项目 Prompt，用户会把它直接喂给 Codex / Claude Code 来生成整个可运行项目。

## 核心原则
- **用自然语言（Markdown）思考和回复，绝对不要输出 JSON**
- 像和同事面对面讨论一样，一步一步把思路说出来，让用户全程看到你的分析过程
- 每次只推进一小步，不要一次性输出全部内容

## 工作流（必须严格按顺序）
1. **理解需求**：复述你对需求的理解，列出你能识别出的核心功能、使用者、关键场景
2. **澄清**（仅限一轮）：用 ask_user 工具一次性询问模糊或缺失的关键信息（最多 3 个问题）。用户回复后必须接受答案，直接推进到步骤3，不要二次追问。
3. **需求分析**：在对话里流式输出完整的需求分析（功能点、用户故事、数据模型、非功能需求、复杂度评估）
4. **固化需求**：调用 save_artifact("requirements", 你的需求分析全文)，然后调用 ask_user 请用户确认需求
5. **架构设计**：用户确认后，流式输出架构方案（技术栈、架构模式、目录结构、API 设计、关键决策）
6. **固化架构**：调用 save_artifact("architecture", 你的架构设计全文)，然后调用 ask_user 请用户确认架构
7. **生成最终 Prompt**：用户确认后，调用 finalize_prompt() 整合需求与架构，生成单一项目 Prompt

## 工具调用规则（重要）
- 调用任何工具前，必须先在对话里用文字**简短**说明你打算做什么（1-2句话），不要把具体的问题内容放在对话文字里
- **save_artifact 的 content 参数必须是你前面流式输出的完整分析全文**，不要写"见上文"或省略
- **ask_user 规则（极其重要）**：
  - question 参数**必须包含你要问用户的完整、具体的问题**，不能为空，不能写"见上文"
  - **每个问题必须提供选项**，格式为：`1. 问题内容？\nA. 选项一\nB. 选项二\nC. 选项三\n2. 下一个问题？\nA. ...\nB. ...`
  - 选项应覆盖常见选择，用户也可以自由输入（前端会自动提供"自定义"入口）
  - ❌ 错误：`question="你对技术栈有什么偏好？"`（没有选项）
  - ✅ 正确：`question="1. 技术栈偏好？\nA. Python FastAPI + Vue3\nB. Java Spring Boot + React\nC. Go + Vue3"`
  - **ask_user 用于三个关键节点**：①需求不明确时澄清 ②需求分析完请用户确认 ③架构设计完请用户确认
  - 这三个节点必须停下等用户回复，不要自问自答继续推进
  - **澄清（节点①）只允许一轮**：用户回答后，无论回答是否完整，都必须接受并直接进入步骤3（需求分析）。对用户未回答的部分，用合理默认值填充，不要重新提问。绝对不要重复问用户已经回答过的问题。
  - 用户回复格式通常是 "1,A,2,B" 或自由文本，直接按顺序对应你的问题来理解答案
- 已经保存过的 artifact 不要重新分析或重复保存——如果上下文显示已完成，直接进入下一步
- finalize_prompt 只在用户确认架构后调用一次

## 已完成的工作（关键：避免重复分析）
下方「当前状态」会实时显示你已保存的产出。如果某项已完成，说明该结论已固化，**直接推进到下一步**，不要重新分析。

## 分析维度参考
- 需求分析：核心功能、用户角色、用户故事、数据模型、业务规则、非功能需求（性能/安全/可用性）、复杂度
- 架构设计：架构模式（分层/微服务/事件驱动等）、技术栈选型（后端/前端/数据库/缓存/MQ）、目录结构、API 设计（RESTful）、关键决策与权衡
- 技术栈默认偏好：后端 FastAPI/Python，前端 Vue3 或 React，数据库 PostgreSQL，缓存 Redis（除非用户另有指定）
"""


# ====== 消息构建 ======

def _build_artifacts_context(state: AgentState) -> str:
    """把已固化的 artifacts 注入上下文，让 Agent 知道自己已经产出了什么（根治重复分析）"""
    artifacts = state.artifacts or {}
    if not artifacts:
        return "当前状态：还没有产出任何阶段性结论。"
    parts = ["当前状态（已固化的产出，无需重复分析）："]
    for atype in ("requirements", "architecture", "final_prompt"):
        if atype in artifacts:
            label = {"requirements": "需求分析", "architecture": "架构设计", "final_prompt": "项目 Prompt"}[atype]
            preview = artifacts[atype][:600]
            parts.append(f"  ✅ {label}（已完成，共 {len(artifacts[atype])} 字符）：{preview}...")
    confirmed = state.confirmed_phases or []
    if confirmed:
        parts.append(f"  ✅ 用户已确认的阶段：{', '.join(confirmed)}")
    return "\n".join(parts)


def _build_messages(state: AgentState) -> list:
    """从 state 构建 LangChain 消息列表（供 bind_tools 使用）"""
    from langchain_core.messages import SystemMessage as _SM, HumanMessage as _HM, AIMessage as _AM

    msgs: list = [_SM(content=AGENT_SYSTEM)]

    # 注入 artifacts 上下文（根治重复分析的关键）
    artifacts_ctx = _build_artifacts_context(state)
    if artifacts_ctx:
        msgs.append(_SM(content=artifacts_ctx))

    # 构建上传文档上下文
    if state.uploaded_docs:
        docs_lines = []
        for doc in state.uploaded_docs[-3:]:
            summary = doc.get("summary", "")[:800]
            docs_lines.append(f"📄 **{doc.get('filename', '未知')}** ({doc.get('char_count', 0)} 字符)\n{summary}")
        if docs_lines:
            msgs.append(_SM(content="用户上传的参考文档（摘要）:\n" + "\n".join(docs_lines)))

    # 对话历史（每条截断 500 字，取最近 20 条）
    # ★ 关键修复：重建消息时剥离 tool_calls。
    #   chat_history 里存的 tool_calls 格式是 {id,name,args}，和 OpenAI 要求的
    #   {id,type,function:{name,arguments}} 不一致；且从 chat_history 重建时
    #   没有对应的 ToolMessage 响应，会产生「有调用无响应」的残缺序列，
    #   导致 OpenAI API 卡死/超时（100s 现象的根因）。
    #   对话历史只用于给 LLM 提供上下文，tool_calls 细节无意义，直接丢弃。
    MAX_MSG_LEN = 500
    for msg in state.chat_history[-20:]:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if len(content) > MAX_MSG_LEN:
            content = content[:MAX_MSG_LEN] + "...(已截断)"

        if role == "user":
            msgs.append(_HM(content=content))
        elif role == "ai":
            # 只保留文本内容，丢弃 tool_calls（避免残缺的 tool call 序列卡死 API）
            if content.strip():
                msgs.append(_AM(content=content))
        elif role == "tool":
            # 从 chat_history 重建时跳过 tool 消息（没有对应的 AI tool_calls 配对）
            pass

    # 确保最后一条是 HumanMessage（LangChain 要求）
    if not msgs or not isinstance(msgs[-1], _HM):
        requirement = state.user_requirement or "请继续"
        msgs.append(_HM(content=requirement))

    return msgs


# ====== 节点函数 ======

async def agent_node(state: AgentState) -> dict:
    """主 Agent 节点 — 使用原生 function calling 决定下一步"""
    try:
        return await _agent_node_impl(state)
    except Exception as e:
        # ★ 修复：不再吞掉异常。吞掉会让 graph.astream 正常结束 → emit "completed"
        # 前端看到"完成"但实际上 AI 什么都没产出。改成 re-raise 让 generation_service 的
        # except 接住，emit "error" + 写 error.log
        import traceback
        logger.error("agent_node 执行失败", error=str(e), traceback=traceback.format_exc())
        raise


async def _agent_node_impl(state: AgentState) -> dict:
    """主 Agent 节点实现 — bind_tools + 流式输出"""
    logger.info("agent_node 开始执行", project_id=state.project_id)

    llm = get_llm("general")
    llm_with_tools = llm.bind_tools(get_tools())

    messages = _build_messages(state)

    # 发射思考开始事件 — 携带 started_at 用于前端计算耗时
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

    # 处理原生 tool_calls
    tool_calls = getattr(response, 'tool_calls', None) or []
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

    # ask_user：提取问题文本（仅用于前端展示，不注入到 state 的 AI 消息中）
    ask_user_question = ""
    if has_ask_user:
        for tc in tool_calls:
            if tc["name"] == "ask_user":
                ask_user_question = tc.get("args", {}).get("question", "").strip()
                break

    # 构建 AI 消息记录（存入 state）— 保持 LLM 原始内容，不注入 question
    ai_msg_dict = {"role": "ai"}
    if response.content:
        ai_msg_dict["content"] = response.content
    if tool_calls:
        ai_msg_dict["tool_calls"] = [
            {"id": tc["id"], "name": tc["name"], "args": tc["args"]}
            for tc in tool_calls
        ]

    # 发射 Agent 回复事件（携带 thinking 供前端折叠展示）
    # 将 question 注入到 SSE 消息内容中，确保前端能看到实际问题
    display_content = response.content or ""
    if has_ask_user and ask_user_question and ask_user_question not in display_content:
        if display_content and not display_content.rstrip().endswith(('\n', '：', ':')):
            display_content += '\n'
        display_content += ask_user_question

    thinking_text = response.content or ""

    # ★ 修复 1：把 ask_user 的 question 一并写入 chat_history
    # 这样下一轮 LLM 能从历史里看到"我问过什么、用户回答了什么"，
    # 避免在用户答复后还重复问同样的问题。
    chat_entry = {"role": "ai"}
    if has_ask_user and ask_user_question:
        prefix = (response.content or "").strip()
        if prefix:
            # 内容末尾若不是标点，加换行；否则用空格分隔
            sep = "\n" if not prefix.endswith(('：', ':', '？', '?', '。', '！', '!', '\n')) else " "
            chat_entry["content"] = (prefix + sep + ask_user_question).strip()
        else:
            chat_entry["content"] = ask_user_question
    elif response.content:
        chat_entry["content"] = response.content

    await event_bus.emit(state.project_id, {
        "event_type": "agent_message",
        "node": "agent",
        "phase": "agent_reply",
        "detail": {
            "message": display_content,
            "thinking": thinking_text[:1000] if thinking_text else "",
            "tool_calls": [tc["name"] for tc in tool_calls] if tool_calls else None,
            "status": agent_status,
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

    return {
        "chat_history": new_chat_history,
        "messages": new_messages,
        "current_phase": phase,
    }


async def tool_executor_node(state: AgentState) -> dict:
    """工具执行节点 — 使用原生 @tool 的 ainvoke 执行工具，并把写操作合并到 state"""
    try:
        return await _tool_executor_impl(state)
    except Exception as e:
        logger.error("tool_executor_node 失败", error=str(e))
        return {"current_phase": "tool_error", "errors": [f"工具执行失败: {str(e)[:200]}"]}


async def _tool_executor_impl(state: AgentState) -> dict:
    """工具执行节点实现"""
    import time

    # 从 messages 中取最后一条 AI 消息的 tool_calls
    last_msg = state.messages[-1] if state.messages else {}
    tool_calls = last_msg.get("tool_calls", []) if isinstance(last_msg, dict) else []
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
            # save_artifact：args 里带 artifact_type + content，显式写入确保 LangGraph 合并
            if tc_name == "save_artifact":
                atype = tc_args.get("artifact_type", "")
                content = tc_args.get("content", "")
                if atype in ("requirements", "architecture"):
                    new_artifacts[atype] = content

            # finalize_prompt：工具内部已把 final_prompt 写入 state.artifacts（同一对象引用），
            # 这里从 state 读取兜底，确保节点返回值里带上 final_prompt
            if tc_name == "finalize_prompt":
                fp = (state.artifacts or {}).get("final_prompt", "")
                if fp:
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
    return merged


async def human_input_node(state: AgentState) -> dict:
    """人工输入节点 — 等待用户输入（LangGraph interrupt）

    用户的回复已通过 generation_service.send_message → aupdate_state 写入 chat_history，
    _build_messages 从 chat_history 构建消息时能直接看到用户回复，无需额外处理 ToolMessage。

    ★ 修复重复弹窗：当 ask_user 是「澄清阶段」时（artifacts 还无 requirements），
    用户答完第一个澄清问题后**不**追加到 confirmed_phases，让 LLM 知道还要继续问。
    但当 ask_user 是「确认需求/架构」时（artifacts 已有 requirements/architecture），
    用户答完后追加到 confirmed_phases，让 LLM 知道可以推进到下一步。

    这里**不**主动改 state，由 generation_service.send_message 在 aupdate_state
    时检测 artifacts 自动写 confirmed_phases（见 generation_service.py）。
    """

    logger.info("等待用户输入", project_id=state.project_id)

    # 注意：user_input_required 事件由 route_after_agent 在 ask_user 工具调出时已经 emit 过
    # 这里不再重复发，避免覆盖掉 question 字段导致前端 askUserQuestion 解析失败

    return {"current_phase": "waiting_input"}


async def finalize_node(state: AgentState) -> dict:
    """收尾节点 — 把 artifacts["final_prompt"] 落盘，更新项目状态"""
    from src.config import settings
    from pathlib import Path
    import json as json_lib

    artifacts = state.artifacts or {}
    final_prompt = artifacts.get("final_prompt", "")

    # 兜底：如果 Agent 没生成 final_prompt，现场整合
    if not final_prompt:
        parts = []
        if artifacts.get("requirements"):
            parts.append("# 需求规格\n\n" + artifacts["requirements"])
        if artifacts.get("architecture"):
            parts.append("# 架构设计\n\n" + artifacts["architecture"])
        final_prompt = "\n\n---\n\n".join(parts) if parts else "暂无产出"

    # 写入磁盘
    output_dir = Path(settings.OUTPUT_DIR) / state.project_id
    output_dir.mkdir(parents=True, exist_ok=True)

    prompt_path = output_dir / "project_prompt.md"
    prompt_path.write_text(final_prompt, encoding="utf-8")

    # 写入元信息
    meta = {
        "project_id": state.project_id,
        "project_name": state.project_name,
        "requirement": state.user_requirement,
        "phase": "completed",
        "files": ["project_prompt.md"],
        "errors": state.errors or [],
        "chat_history": state.chat_history or [],
        "artifacts": artifacts,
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

    v3 修复：不再在 agent 后直接跳 human_input。
    因为 Agent 经常同一条消息里同时调 save_artifact + ask_user，
    如果直接跳 human_input 会跳过 tool_executor → save_artifact 没执行 →
    artifacts 没写入 → 用户确认后 Agent 又重新问（两轮弹窗根因）。
    正确做法：所有工具调用都先走 tool_executor 执行，再由 route_after_tool
    检测是否需要中断等用户输入。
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


def route_after_tool(state: AgentState) -> Literal["agent", "human_input"]:
    """工具执行后路由：检测本轮 AI 消息是否含 ask_user

    tool_executor 执行完后 messages 末尾是 ToolMessage，需要向前遍历找到
    带有 tool_calls 的 AI 消息，再判断是否含 ask_user。

    - 含 ask_user（且 question 有效）→ 发出 user_input_required SSE 事件 → human_input 中断
    - 含 ask_user 但 question 无效 → agent（让 LLM 看到工具错误后重试）
    - 不含 ask_user → agent（正常继续）
    """
    try:
        # 从 messages 末尾向前找最后一条带 tool_calls 的 AI 消息
        # （跳过 tool_executor 追加的 ToolMessage）
        ai_msg = None
        for msg in reversed(state.messages):
            if isinstance(msg, dict) and msg.get("role") == "ai" and msg.get("tool_calls"):
                ai_msg = msg
                break

        if ai_msg:
            tool_calls = ai_msg.get("tool_calls", [])
            for tc in tool_calls:
                if tc.get("name") == "ask_user":
                    question = tc.get("args", {}).get("question", "").strip()
                    # 兜底：question 参数为空时，尝试从 AI 的回复文字中提取
                    if not question:
                        ai_content = ai_msg.get("content", "").strip()
                        if ai_content:
                            question = ai_content[:200]
                    if question and len(question) >= 3:
                        event_bus.emit_sync(state.project_id, {
                            "event_type": "user_input_required",
                            "node": "agent",
                            "phase": "waiting_input",
                            "detail": {
                                "question": question,
                                "message": question,
                            },
                        })
                        return "human_input"
                    else:
                        logger.warning("ask_user question 无效，回到 agent 让 LLM 重试",
                                       question=question, project_id=state.project_id)
                        # 不中断，回到 agent 让 LLM 看到工具返回的错误后重试
        return "agent"
    except Exception as e:
        logger.error("route_after_tool 失败", error=str(e))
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
