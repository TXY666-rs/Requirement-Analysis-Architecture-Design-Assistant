"""Agent 工具定义 — 使用 LangChain @tool 装饰器 + RunnableConfig 注入 AgentState"""
from __future__ import annotations
import json
import structlog
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig

logger = structlog.get_logger()


@tool
async def analyze_requirements(config: RunnableConfig) -> str:
    """分析用户需求，拆解功能点、用户故事、数据模型。当用户描述了新需求时使用。"""
    state = config["configurable"]["state"]
    from src.agents.requirements_agent import requirements_agent_node
    result = await requirements_agent_node(state)
    return json.dumps(result, ensure_ascii=False, default=str)


@tool
async def design_architecture(config: RunnableConfig) -> str:
    """设计系统架构，选择技术栈、架构模式、目录结构。需求分析完成后使用。"""
    state = config["configurable"]["state"]
    from src.agents.architect import architect_node
    result = await architect_node(state)
    return json.dumps(result, ensure_ascii=False, default=str)


@tool
async def generate_docs(config: RunnableConfig) -> str:
    """生成项目文档（PRD、架构文档、API 设计）。需求和架构都确认后使用。"""
    state = config["configurable"]["state"]
    from src.agents.docs_writer import docs_writer_node
    result = await docs_writer_node(state)
    return json.dumps(result, ensure_ascii=False, default=str)


@tool
async def search_knowledge(query: str, config: RunnableConfig) -> str:
    """从知识库检索相关信息（架构模式、最佳实践、技术文档）。需要参考技术方案时使用。"""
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
    """向用户提问或请求确认。当需求不明确、需要用户做选择、或需要确认方案时使用。"""
    return f"已向用户提问: {question}"


# ====== 工具集合 ======

ALL_TOOLS = [analyze_requirements, design_architecture, generate_docs, search_knowledge, ask_user]


def get_tools() -> list:
    """获取所有可用工具（供 bind_tools 使用）"""
    return ALL_TOOLS


def get_tool_by_name(name: str):
    """根据名称获取工具"""
    for t in ALL_TOOLS:
        if t.name == name:
            return t
    return None
