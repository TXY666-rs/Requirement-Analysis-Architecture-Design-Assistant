"""Agent 工具定义 — 对话式 ReAct 架构（v3）

设计理念：仿照 Codex/Claude Code，认知过程（需求分析/架构设计）由 Agent 在对话流里
自然输出，工具只承担「固化动作」：保存结论、检索知识、向用户提问、收尾生成最终 Prompt。

工具清单：
- save_artifact(artifact_type, content)  把阶段性结论固化到 state.artifacts
- search_knowledge(query)                检索知识库 + 用户上传文档
- ask_user(question)                     在关键决策点停下来问用户
- finalize_prompt()                      整合 artifacts 生成最终项目 Prompt 并落盘
"""
from __future__ import annotations
import structlog
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig

logger = structlog.get_logger()

# artifacts 的合法类型（也用于前端友好显示）
ARTIFACT_LABELS = {
    "requirements": "需求分析",
    "architecture": "架构设计",
    "final_prompt": "项目 Prompt",
}


@tool
async def save_artifact(artifact_type: str, content: str, config: RunnableConfig) -> str:
    """保存阶段性产出结论（需求文档/架构方案）。当你完成需求分析或架构设计时调用。

    Args:
        artifact_type: 产出类型，必须是 "requirements"（需求分析）或 "architecture"（架构设计）
        content: 完整的 Markdown 文本内容
    """
    state = config["configurable"]["state"]

    if artifact_type not in ("requirements", "architecture"):
        return f"错误：artifact_type 必须是 'requirements' 或 'architecture'，收到 '{artifact_type}'"

    # 直接写入 state.artifacts（LangGraph 会合并返回的 dict）
    artifacts = dict(state.artifacts or {})
    artifacts[artifact_type] = content

    label = ARTIFACT_LABELS.get(artifact_type, artifact_type)
    logger.info("保存阶段性产出", artifact_type=artifact_type, length=len(content))

    return f"已保存【{label}】（{len(content)} 字符）。该结论已记录，后续无需重复分析。"


@tool
async def search_knowledge(query: str, config: RunnableConfig) -> str:
    """从知识库检索相关信息（架构模式、最佳实践、技术文档）或用户上传的文档。需要参考技术方案时使用。

    Args:
        query: 检索关键词或问题
    """
    state = config["configurable"]["state"]
    from src.core.rag_engine import rag_engine

    search_query = query or state.user_requirement

    # 1. 搜索知识库
    kb_results = await rag_engine.retrieve(search_query, agent_type="general", top_k=5, rerank_top_n=3)

    # 2. 搜索用户上传的文档
    user_doc_results = []
    try:
        from src.core.doc_vectorizer import search_user_docs
        user_doc_results = search_user_docs(search_query, project_id=state.project_id, top_k=5)
    except Exception:
        pass

    if not kb_results and not user_doc_results:
        return "未找到相关知识"

    formatted = []
    if user_doc_results:
        formatted.append("=== 用户上传文档 ===")
        for r in user_doc_results:
            formatted.append(f"【{r['source']}】{r['content'][:400]}")
    if kb_results:
        formatted.append("=== 知识库 ===")
        for r in kb_results:
            formatted.append(f"【{r.source}】{r.content[:300]}")

    return "\n\n".join(formatted)


@tool
async def ask_user(question: str, config: RunnableConfig) -> str:
    """向用户提问或请求确认。当需求不明确、需要用户做选择、或需要确认方案时使用。

    注意：用户回答后，必须接受答案并直接推进到工作流的下一步。不要重复提问或追问已回答的问题。

    Args:
        question: 要问用户的问题（**必填**，不能为空，必须包含完整的、具体的问题内容）
    """
    if not question or not question.strip():
        return "错误：ask_user 的 question 参数不能为空。请重新调用并传入完整的、具体的问题内容。"

    # ask_user 工具本身的实现很轻量。
    # 真正的"人机协作"机制由 route_after_agent 识别 ask_user 工具调用
    # 后路由到 human_input 节点（interrupt_before=["human_input"] 暂停），
    # 用户的回答通过 generation_service.send_message → aupdate_state + astream(None) 喂回来。
    #
    # 这个函数返回的字符串会作为 ToolMessage 喂给 LLM，提示它"用户已答"。
    return f"已向用户提出问题：{question.strip()[:200]}。等待用户回复。"


@tool
async def finalize_prompt(config: RunnableConfig) -> str:
    """生成最终的项目 Prompt。当需求和架构都确认后调用，整合所有产出为一段可喂给 Codex/Claude Code 的单一长 Prompt。

    调用前请确保已通过 save_artifact 保存了 requirements 和 architecture。
    """
    state = config["configurable"]["state"]
    from src.core.llm_router import get_llm

    artifacts = state.artifacts or {}
    requirements = artifacts.get("requirements", "")
    architecture = artifacts.get("architecture", "")

    if not requirements and not architecture:
        return "错误：还没有保存任何需求或架构产出，请先完成分析并调用 save_artifact。"

    # 用 LLM 把需求 + 架构整合成一段连贯的、可直接喂给代码生成 Agent 的单一长 Prompt
    llm = get_llm("general")

    integration_prompt = f"""你是一个 Prompt 工程专家。请把下面的需求分析和架构设计整合成**一段单一的、连贯的项目 Prompt**，
这段 Prompt 将被直接喂给 Codex / Claude Code 等代码生成 Agent，用来生成整个可运行项目。

## 整合要求
1. 输出一段完整的 Markdown，**不要**用 JSON
2. 以"你是一个全栈开发专家，请根据以下规格开发一个完整项目"开头
3. 包含：项目概述、技术栈、核心功能、数据模型、API 设计、目录结构、开发步骤、关键约束
4. 语言要清晰、可执行，让代码 Agent 能照着做
5. 保留原始需求和架构中的所有关键决策和细节，不要遗漏

## 需求分析
{requirements}

## 架构设计
{architecture}

请输出整合后的单一项目 Prompt。"""

    response = await llm.ainvoke(integration_prompt)
    final_prompt = response.content

    # 写入 state.artifacts（finalize_node 会从这里读取并落盘）
    artifacts["final_prompt"] = final_prompt

    logger.info("最终项目 Prompt 生成完成", length=len(final_prompt))
    return f"项目 Prompt 已生成（{len(final_prompt)} 字符），即将完成并保存。"


# ====== 工具集合 ======

ALL_TOOLS = [save_artifact, search_knowledge, ask_user, finalize_prompt]


def get_tools() -> list:
    """获取所有可用工具（供 bind_tools 使用）"""
    return ALL_TOOLS


def get_tool_by_name(name: str):
    """根据名称获取工具"""
    for t in ALL_TOOLS:
        if t.name == name:
            return t
    return None
