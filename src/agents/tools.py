"""Agent 工具定义 — 对话式 ReAct
"""
from __future__ import annotations
import structlog
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig
from pathlib import Path

from src.core.stages import ARTIFACT_LABELS, STAGE_ORDER
from src.config import settings

logger = structlog.get_logger()


# ====== 工具：检索知识 ======

@tool
async def search_knowledge(query: str, config: RunnableConfig) -> str:
    """从知识库检索架构模式、最佳实践、技术文档，或搜索用户上传的参考文档。

    Args:
        query: 检索关键词或问题
    """
    state = config["configurable"]["state"]
    from src.core.rag_engine import rag_engine

    search_query = query or state.user_requirement

    # 1. 搜索知识库
    try:
        kb_results = await rag_engine.retrieve(search_query, agent_type="general", top_k=5, rerank_top_n=3)
    except Exception as e:
        logger.warning("知识库检索失败", error=str(e))
        kb_results = []
    user_doc_results = []
    try:
        import asyncio
        from src.core.doc_vectorizer import search_user_docs
        user_doc_results = await asyncio.to_thread(
            search_user_docs, search_query, project_id=state.project_id, top_k=5
        )
    except Exception as e:
        # ★ B24 修复：不再静默吞掉异常，至少记录日志便于排查
        logger.warning("用户文档检索失败", project_id=state.project_id, error=str(e))

    if not kb_results and not user_doc_results:
        return "未找到相关知识。"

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


# ====== 工具：主动询问用户 ======

@tool
async def ask_user(
    questions: list[dict],
    config: RunnableConfig,
) -> str:
    """向用户提问或请求确认。传入结构化的问题列表，前端会渲染为可点击的选项卡片。
    Args:
        questions: 问题列表，每个元素格式为：
                   {
                     "question": "问题文本",
                     "options": [
                       {"label": "A", "text": "选项1描述"},
                       {"label": "B", "text": "选项2描述"},
                       {"label": "C", "text": "选项3描述"}
                     ]
                   }
                   - question: 问题正文，必填
                   - options: 选项列表，每项包含 label（A/B/C/D）和 text（选项描述）
                   - 支持单个问题或多个问题（列表多个元素）
                   - 推荐一次问完所有需要澄清的问题

                   示例（单问题）：
                   [{"question": "技术栈偏好？", "options": [
                     {"label": "A", "text": "FastAPI + Vue"},
                     {"label": "B", "text": "Spring Boot + React"}
                   ]}]

                   示例（多问题）：
                   [
                     {"question": "项目类型？", "options": [
                       {"label": "A", "text": "Web 应用"},
                       {"label": "B", "text": "移动端 App"},
                       {"label": "C", "text": "桌面应用"}
                     ]},
                     {"question": "数据库选型？", "options": [
                       {"label": "A", "text": "PostgreSQL"},
                       {"label": "B", "text": "MySQL"},
                       {"label": "C", "text": "MongoDB"}
                     ]}
                   ]
    """
    if not questions:
        return "错误：ask_user 的 questions 参数不能为空。请重新调用并传入完整的问题列表。"
    valid_count = 0
    for q in questions:
        if isinstance(q, dict) and q.get("question"):
            valid_count += 1

    if valid_count == 0:
        return "错误：questions 列表中没有有效的问题。每个问题必须包含 question 字段。"

    return f"已向用户提出 {valid_count} 个问题。等待用户回复。"


# ====== 工具：导出 Markdown 文件 ======

@tool
async def export_markdown(
    artifact_types: list[str],
    filename: str,
    config: RunnableConfig,
) -> str:
    """把已生成的 artifacts 导出为 .md 文件，供用户下载。

    Args:
        artifact_types: 要导出的 artifact 类型列表，例如 ["requirements", "architecture"]
        filename: 导出的文件名（不含扩展名），例如 "需求分析" 或 "完整方案"
    """
    state = config["configurable"]["state"]
    artifacts = state.artifacts or {}

    # 校验 artifact_types
    invalid = [t for t in artifact_types if t not in STAGE_ORDER]
    if invalid:
        return f"错误：未知的 artifact 类型 {invalid}，可选 {STAGE_ORDER}"

    # 收集内容
    sections = []
    for atype in artifact_types:
        content = artifacts.get(atype, "")
        if not content:
            continue
        label = ARTIFACT_LABELS.get(atype, atype)
        sections.append(f"# {label}\n\n{content}")

    if not sections:
        return "错误：所选 artifact 都没有内容，请先生成对应分析。"

    # ★ 特殊处理：同时导出 requirements + architecture 时自动生成 final_prompt 章节
    if set(artifact_types) >= {"requirements", "architecture"} and "final_prompt" not in artifact_types:
        from src.core.llm_router import get_llm
        try:
            llm = await get_llm("general", user_id=state.user_id)
            integration_prompt = f"""你是 Prompt 工程专家。请把下面的需求和架构整合为**一段连贯的项目 Prompt**，
这段 Prompt 将被直接喂给 Codex / Claude Code 等代码生成 Agent 来生成整个可运行项目。
要求：
1. 输出完整 Markdown
2. 以"你是一个全栈开发专家，请根据以下规格开发一个完整项目"开头
3. 包含：项目概述、技术栈、核心功能、数据模型、API 设计、目录结构、开发步骤、关键约束
4. 语言清晰可执行，保留原始决策和细节

## 需求分析
{artifacts.get("requirements", "")}

## 架构设计
{artifacts.get("architecture", "")}

请输出整合后的单一项目 Prompt。"""
            response = await llm.ainvoke(integration_prompt)
            final_prompt = response.content
            # 顺手存到 state.artifacts（保持兼容）
            artifacts["final_prompt"] = final_prompt
            sections.append(f"# 项目 Prompt（整合版）\n\n{final_prompt}")
            logger.info("导出时自动整合 final_prompt", project_id=state.project_id, length=len(final_prompt))
        except Exception as e:
            logger.warning("自动整合 final_prompt 失败，跳过该章节", error=str(e))

    # 写入文件
    output_dir = Path(settings.OUTPUT_DIR) / state.project_id / "exports"
    output_dir.mkdir(parents=True, exist_ok=True)

    # 清理文件名
    safe_filename = "".join(c for c in filename if c.isalnum() or c in ("-", "_", " ")).strip() or "export"
    file_path = output_dir / f"{safe_filename}.md"
    file_path.write_text("\n\n---\n\n".join(sections), encoding="utf-8")

    # 返回下载 URL（前端可直接用）
    relative_path = file_path.relative_to(Path(settings.OUTPUT_DIR))
    download_url = f"/api/v2/projects/{state.project_id}/download-file?path={relative_path.as_posix()}"

    return (
        f"已导出到 {file_path}\n"
        f"包含章节：{', '.join(ARTIFACT_LABELS.get(t, t) for t in artifact_types if artifacts.get(t))}\n"
        f"下载链接：{download_url}"
    )


# ====== 工具：更新某个 artifact ======

@tool
async def update_artifact(
    artifact_type: str,
    content: str,
    config: RunnableConfig,
) -> str:
    """更新或修改某个已存在的 artifact（按需调用，例如用户说"需求第 3 条改一下"）。

    Args:
        artifact_type: 要更新的 artifact 类型
        content: 新的完整内容（覆盖式更新）
    """
    state = config["configurable"]["state"]

    if artifact_type not in STAGE_ORDER:
        return f"错误：artifact_type 必须是 {STAGE_ORDER} 之一，收到 '{artifact_type}'"

    if not content or not content.strip():
        return "错误：content 参数不能为空。"

    artifacts = dict(state.artifacts or {})
    artifacts[artifact_type] = content

    label = ARTIFACT_LABELS.get(artifact_type, artifact_type)
    logger.info("更新 artifact", artifact_type=artifact_type, length=len(content))

    return f"已更新【{label}】（{len(content)} 字符）。用户可以查看最新版本。"


# ====== 工具：生成最终 Prompt（用户主动触发） ======

@tool
async def generate_final_prompt(config: RunnableConfig) -> str:
    """整合 requirements + architecture 为单一长 Prompt，存入 state.artifacts["final_prompt"]。

    注意：这个工具是**用户主动触发**的——两种方式：
    1. 用户在前端点击「生成最终 Prompt」按钮
    2. 用户在对话里**显式说**「生成最终 Prompt」/「整合 Prompt」/「生成吧」，LLM 自主调用
    LLM 不会在没有用户明确指令时主动调本工具。
    调用前必须确认 requirements 和 architecture 都已生成。
    """
    state = config["configurable"]["state"]
    from src.core.llm_router import get_llm

    artifacts = state.artifacts or {}
    requirements = artifacts.get("requirements", "")
    architecture = artifacts.get("architecture", "")

    if not requirements and not architecture:
        return "错误：还没有生成任何需求或架构，请先和用户讨论生成。"

    if artifacts.get("final_prompt"):
        return f"项目 Prompt 已经生成（{len(artifacts['final_prompt'])} 字符），如需更新请直接调用 update_artifact。"

    llm = await get_llm("general", user_id=state.user_id)
    integration_prompt = f"""你是 Prompt 工程专家。请把下面的需求和架构整合为**一段连贯的项目 Prompt**，
这段 Prompt 将被直接喂给 Codex / Claude Code 等代码生成 Agent 来生成整个可运行项目。

要求：
1. 输出完整 Markdown
2. 以"你是一个全栈开发专家，请根据以下规格开发一个完整项目"开头
3. 包含：项目概述、技术栈、核心功能、数据模型、API 设计、目录结构、开发步骤、关键约束
4. 语言清晰可执行，保留原始决策和细节

## 需求分析
{requirements}

## 架构设计
{architecture}

请输出整合后的单一项目 Prompt。"""
    response = await llm.ainvoke(integration_prompt)
    final_prompt = response.content

    artifacts["final_prompt"] = final_prompt
    logger.info("生成最终 Prompt", project_id=state.project_id, length=len(final_prompt))
    return f"项目 Prompt 已生成（{len(final_prompt)} 字符），现在可以调 export_markdown 导出。"


# ====== 工具集合 ======

ALL_TOOLS = [
    search_knowledge,
    ask_user,
    export_markdown,
    update_artifact,
    generate_final_prompt,
]


def get_tools() -> list:
    """获取所有可用工具（供 bind_tools 使用）"""
    return ALL_TOOLS


def get_tool_by_name(name: str):
    """根据名称获取工具"""
    for t in ALL_TOOLS:
        if t.name == name:
            return t
    return None
