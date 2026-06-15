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


# ====== 主 Agent 系统提示 ======

AGENT_SYSTEM = """你是一个 AI 架构助手，帮助用户进行需求分析、架构设计和文档生成。

## 工作流程
1. 理解用户需求
2. 调用 analyze_requirements 分析需求
3. 向用户确认需求（如果需要）
4. 调用 design_architecture 设计架构
5. 向用户确认架构（如果需要）
6. 调用 generate_docs 生成文档
7. 向用户展示最终结果

## 工具调用规则（重要）
- **调用任何工具之前，必须先输出一段文字说明你打算做什么、为什么这样做**
- **每个工具只调用一次，不要重复调用同一个工具**
- **工具返回结果后，直接推进到下一步，不要再次调用已完成的工具**
- 当工具返回"已完成"状态时，说明该步骤已经做完，你应该：
  - 向用户简要汇报结果
  - 决定是否需要用户确认
  - 推进到下一个步骤

## 交互原则
- 主动与用户沟通，不要默默执行
- 遇到模糊需求时，使用 ask_user 向用户确认
- 重要决策前征求用户意见
- 用简洁清晰的语言解释你的思考过程
- 每次只做一件事，等用户确认后再继续
"""


# ====== 消息构建 ======

def _build_messages(state: AgentState) -> list:
    """从 state 构建 LangChain 消息列表（供 bind_tools 使用）"""
    msgs = [SystemMessage(content=AGENT_SYSTEM)]

    # 构建当前状态摘要
    status_parts = []
    if state.requirements_spec:
        status_parts.append("✅ 需求分析已完成")
    if state.architecture_doc:
        status_parts.append("✅ 架构设计已完成")
    if state.documentation:
        status_parts.append("✅ 文档生成已完成")

    if status_parts:
        msgs.append(SystemMessage(content="当前状态:\n" + "\n".join(status_parts)))

    # 构建上传文档上下文
    if state.uploaded_docs:
        docs_lines = []
        for doc in state.uploaded_docs[-3:]:
            summary = doc.get("summary", "")[:800]
            docs_lines.append(f"📄 **{doc.get('filename', '未知')}** ({doc.get('char_count', 0)} 字符)\n{summary}")
        if docs_lines:
            msgs.append(SystemMessage(content="用户上传的参考文档（摘要）:\n" + "\n".join(docs_lines)))

    # 对话历史（每条截断 500 字，取最近 10 条）
    MAX_MSG_LEN = 500
    for msg in state.chat_history[-10:]:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if len(content) > MAX_MSG_LEN:
            content = content[:MAX_MSG_LEN] + "...(已截断)"

        if role == "user":
            msgs.append(HumanMessage(content=content))
        elif role == "ai":
            # 跳过没有实质内容的 AI 消息（避免空消息报错）
            if content.strip():
                msgs.append(AIMessage(content=content))
        elif role == "tool":
            tool_call_id = msg.get("tool_call_id", "")
            if tool_call_id:
                msgs.append(ToolMessage(content=content, tool_call_id=tool_call_id))

    # 确保最后一条是 HumanMessage（LangChain 要求）
    if not msgs or not isinstance(msgs[-1], HumanMessage):
        requirement = state.user_requirement or "请继续"
        msgs.append(HumanMessage(content=requirement))

    return msgs


# ====== 节点函数 ======

async def agent_node(state: AgentState) -> dict:
    """主 Agent 节点 — 使用原生 function calling 决定下一步"""
    try:
        return await _agent_node_impl(state)
    except Exception as e:
        logger.error("agent_node 执行失败", error=str(e))
        error_msg = f"抱歉，处理您的请求时遇到了错误: {str(e)[:200]}"
        return {
            "chat_history": list(state.chat_history) + [{"role": "ai", "content": error_msg}],
            "messages": list(state.messages) + [{"role": "ai", "content": error_msg}],
            "current_phase": "error",
        }


async def _agent_node_impl(state: AgentState) -> dict:
    """主 Agent 节点实现 — bind_tools + 流式输出"""
    logger.info("agent_node 开始执行", project_id=state.project_id)

    llm = get_llm("general")
    llm_with_tools = llm.bind_tools(get_tools())

    messages = _build_messages(state)

    # 发射思考开始事件
    await event_bus.emit(state.project_id, {
        "event_type": "agent_thinking",
        "node": "agent",
        "phase": "thinking",
        "detail": {"message": "正在思考..."},
    })

    # 流式调用 LLM，逐 chunk 推送文本内容给前端
    response = None
    async for chunk in llm_with_tools.astream(messages):
        if not response:
            response = chunk
        else:
            response = response + chunk  # LangChain AIMessageChunk 累加

        # 流式推送文本内容（工具调用时 content 为空，不会触发）
        if hasattr(chunk, 'content') and chunk.content:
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
            "detail": {"tool": tc["name"], "arguments": tc.get("args", {})},
        })

    # 构建 AI 消息记录（存入 state）
    ai_msg_dict = {"role": "ai"}
    if response.content:
        ai_msg_dict["content"] = response.content
    if tool_calls:
        ai_msg_dict["tool_calls"] = [
            {"id": tc["id"], "name": tc["name"], "args": tc["args"]}
            for tc in tool_calls
        ]

    # 判断 agent 状态（兼容前端 SSE：detail.status）
    has_ask_user = any(tc["name"] == "ask_user" for tc in tool_calls)
    agent_status = "waiting_user" if has_ask_user else ("continue" if tool_calls else "done")

    # 发射 Agent 回复事件（携带 thinking 供前端折叠展示）
    thinking_text = response.content or ""
    await event_bus.emit(state.project_id, {
        "event_type": "agent_message",
        "node": "agent",
        "phase": "agent_reply",
        "detail": {
            "message": response.content or "",
            "thinking": thinking_text[:1000] if thinking_text else "",
            "tool_calls": [tc["name"] for tc in tool_calls] if tool_calls else None,
            "status": agent_status,
        },
    })

    # 更新对话历史
    new_chat_history = list(state.chat_history)
    new_messages = list(state.messages)

    # 添加 AI 消息
    new_chat_history.append(ai_msg_dict)
    new_messages.append(ai_msg_dict)

    # ask_user：将问题文本存入 messages 和 chat_history（防止恢复后重复提问）
    if has_ask_user:
        for tc in tool_calls:
            if tc["name"] == "ask_user":
                question = tc.get("args", {}).get("question", "")
                if question:
                    q_msg = {"role": "ai", "content": question}
                    new_chat_history.append(q_msg)
                    new_messages.append(q_msg)
                break

    # 判断当前阶段
    phase = "agent_thinking"
    if not tool_calls and not response.content:
        phase = "waiting_input"

    return {
        "chat_history": new_chat_history,
        "messages": new_messages,
        "current_phase": phase,
    }


def _build_tool_summary(tool_name: str, result: dict) -> str:
    """构建工具执行结果摘要（供 LLM 理解，而非原始 JSON）"""
    if not isinstance(result, dict):
        return str(result)[:500]

    if tool_name == "analyze_requirements":
        spec = result.get("requirements_spec", {})
        if isinstance(spec, dict):
            name = spec.get("project_name", "未命名")
            features = spec.get("features", [])
            stories = len(spec.get("user_stories", []))
            models = len(spec.get("data_models", []))
            complexity = spec.get("estimated_complexity", "medium")
            questions = spec.get("clarification_questions", [])
            feature_names = ", ".join(f.get("name", "") for f in features[:5])[:150]
            summary = f"[需求分析已完成]\n项目: {name}\n{len(features)}个功能点: {feature_names}\n{stories}个用户故事, {models}个数据模型 | 复杂度: {complexity}"
            if questions:
                summary += f"\n待澄清: {'; '.join(questions[:3])[:200]}"
            summary += "\n请向用户确认需求后继续下一步"
            return summary
        return "[需求分析已完成]"

    elif tool_name == "design_architecture":
        arch = result.get("architecture_doc", {})
        if isinstance(arch, dict):
            pattern = arch.get("architecture_pattern", "")
            stack = arch.get("tech_stack", {})
            apis = len(arch.get("api_design", []))
            decisions = arch.get("key_decisions", [])
            stack_str = ", ".join(f"{k}:{v}" for k, v in stack.items() if v)[:100]
            decisions_str = "; ".join(decisions[:3])[:200]
            raw_design = arch.get("raw_design", "")[:300]
            summary = f"[架构设计已完成]\n模式: {pattern}\n技术栈: {stack_str}\n{apis}个API, {len(decisions)}个关键决策"
            if decisions_str:
                summary += f"\n关键决策: {decisions_str}"
            if raw_design:
                summary += f"\n设计说明: {raw_design}"
            summary += "\n请向用户确认架构方案后继续下一步"
            return summary
        return "[架构设计已完成]"

    elif tool_name == "generate_docs":
        doc = result.get("documentation", "")
        return f"[文档生成已完成] 共{len(doc)}字符 | 请向用户展示最终结果"

    elif tool_name == "search_knowledge":
        content = str(result)[:400]
        return f"[知识检索完成]\n{content}"

    elif tool_name == "ask_user":
        return f"[已记录用户提问]"

    # 通用 fallback
    messages = result.get("messages", [])
    if messages and isinstance(messages, list):
        return messages[-1].get("content", "")[:500]
    return str(result)[:500]


async def tool_executor_node(state: AgentState) -> dict:
    """工具执行节点 — 使用原生 @tool 的 ainvoke 执行工具"""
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

    for tc in tool_calls:
        tc_id = tc.get("id", "")
        tc_name = tc.get("name", "")
        tc_args = tc.get("args", {})

        tool = get_tool_by_name(tc_name)
        if not tool:
            logger.warning("未知工具", tool=tc_name)
            error_msg = ToolMessage(content=f"未知工具: {tc_name}", tool_call_id=tc_id)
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

            # 解析结果，合并关键字段到 state
            tool_result = {}
            if isinstance(result, str):
                try:
                    tool_result = json.loads(result)
                except (json.JSONDecodeError, TypeError):
                    tool_result = {}

                if isinstance(tool_result, dict):
                    if tool_result.get("requirements_spec"):
                        merged["requirements_spec"] = tool_result["requirements_spec"]
                    if tool_result.get("architecture_doc"):
                        merged["architecture_doc"] = tool_result["architecture_doc"]
                    if tool_result.get("documentation"):
                        merged["documentation"] = tool_result["documentation"]

            # 创建简洁的 ToolMessage（让 LLM 明确知道工具已完成）
            summary = _build_tool_summary(tc_name, tool_result)
            new_messages.append({
                "role": "tool",
                "content": summary,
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
    return merged


async def human_input_node(state: AgentState) -> dict:
    """人工输入节点 — 等待用户输入（LangGraph interrupt）"""
    logger.info("等待用户输入", project_id=state.project_id)

    await event_bus.emit(state.project_id, {
        "event_type": "user_input_required",
        "node": "agent",
        "phase": "waiting_input",
        "detail": {"message": "等待您的输入..."},
    })

    return {"current_phase": "waiting_input"}


async def finalize_node(state: AgentState) -> dict:
    from src.config import settings
    from pathlib import Path
    import json as json_lib

    # 生成最终文档
    docs = []
    if state.requirements_spec:
        docs.append("# 需求规格\n\n" + state.requirements_spec.raw_analysis)
    if state.architecture_doc:
        docs.append("# 架构设计\n\n" + state.architecture_doc.raw_design)
    if state.documentation:
        docs.append("# 项目文档\n\n" + state.documentation)

    final_doc = "\n\n---\n\n".join(docs) if docs else "暂无文档输出"

    # 写入磁盘
    output_dir = Path(settings.OUTPUT_DIR) / state.project_id
    output_dir.mkdir(parents=True, exist_ok=True)

    doc_path = output_dir / "project_docs.md"
    doc_path.write_text(final_doc, encoding="utf-8")

    # 写入元信息
    meta = {
        "project_id": state.project_id,
        "project_name": state.project_name,
        "requirement": state.user_requirement,
        "phase": "completed",
        "files": ["project_docs.md"],
        "errors": state.errors or [],
        "chat_history": state.chat_history or [],
        "requirements_spec": state.requirements_spec if hasattr(state.requirements_spec, "model_dump") else state.requirements_spec,
        "architecture_doc": state.architecture_doc if hasattr(state.architecture_doc, "model_dump") else state.architecture_doc,
    }
    (output_dir / "project.json").write_text(
        json_lib.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    logger.info("项目文档已输出", output_dir=str(output_dir))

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

    status_msg = f"项目文档生成完成，已输出到 {output_dir}"
    return {
        "final_output": status_msg,
        "documentation": final_doc,
        "current_phase": "completed",
        "messages": list(state.messages) + [{"role": "ai", "content": status_msg}],
    }


# ====== 路由函数 ======

def route_after_agent(state: AgentState) -> Literal["tool_executor", "human_input", "finalize"]:
    """Agent 后路由：检查最后一条 AI 消息是否包含 tool_calls"""
    try:
        last_msg = state.messages[-1] if state.messages else {}
        if isinstance(last_msg, dict):
            tool_calls = last_msg.get("tool_calls", [])
            if tool_calls:
                # 死循环检测：同一工具被调用 3 次以上 → 强制结束
                call_counts: dict[str, int] = {}
                for msg in state.messages:
                    if isinstance(msg, dict):
                        for tc in msg.get("tool_calls", []):
                            name = tc.get("name", "")
                            call_counts[name] = call_counts.get(name, 0) + 1
                for tc in tool_calls:
                    name = tc.get("name", "")
                    if call_counts.get(name, 0) >= 3:
                        logger.warning("死循环检测：工具重复调用过多，强制结束", tool=name, count=call_counts[name])
                        return "finalize"

                # ask_user 工具 → 提取问题并发射到前端，然后中断到 human_input
                for tc in tool_calls:
                    if tc.get("name") == "ask_user":
                        question = tc.get("args", {}).get("question", "")
                        event_bus.emit_sync(state.project_id, {
                            "event_type": "user_input_required",
                            "node": "agent",
                            "phase": "waiting_input",
                            "detail": {
                                "question": question,
                                "message": question or "等待您的输入...",
                            },
                        })
                        return "human_input"
                return "tool_executor"

        if state.current_phase == "waiting_input":
            return "human_input"

        return "finalize"
    except Exception as e:
        logger.error("route_after_agent 失败", error=str(e))
        return "finalize"


def route_after_tool(state: AgentState) -> Literal["agent"]:
    """工具执行后路由：回到 Agent 继续思考"""
    return "agent"


# ====== DAG 拓扑发射 ======

async def emit_dag_topology(project_id: str, initial_state: dict):
    """发射 DAG 拓扑事件"""
    nodes = [
        {"id": "agent", "label": "AI 助手", "type": "agent"},
        {"id": "tool_executor", "label": "工具执行", "type": "tool"},
        {"id": "human_input", "label": "用户输入", "type": "human"},
        {"id": "finalize", "label": "完成", "type": "terminal"},
    ]
    edges = [
        {"from": "agent", "to": "tool_executor", "condition": "调用工具"},
        {"from": "agent", "to": "human_input", "condition": "需要用户输入"},
        {"from": "agent", "to": "finalize", "condition": "任务完成"},
        {"from": "tool_executor", "to": "agent", "condition": "工具执行完成"},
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
        "human_input": "human_input",
        "finalize": "finalize",
    })

    builder.add_conditional_edges("tool_executor", route_after_tool, {
        "agent": "agent",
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
