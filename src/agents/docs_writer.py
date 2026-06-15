"""Docs Writer Agent — PRD + 架构文档 + API 设计文档生成"""
from __future__ import annotations
import structlog
from src.core.state import AgentState
from src.core.llm_router import get_llm
from src.core.rag_engine import rag_engine
from src.core.agent_utils import agent_node
from src.core.event_bus import event_bus

logger = structlog.get_logger()

DOCS_SYSTEM = """你是一个资深技术文档工程师，负责生成规范的项目文档。

## 输出内容
1. **PRD 文档**: 产品需求文档，包含功能描述、用户故事、验收标准
2. **架构设计文档**: 技术架构、技术选型、目录结构、关键决策
3. **API 设计文档**: RESTful API 接口定义

## 输出格式（Markdown）
输出完整的 Markdown 文档，包含以下章节：

# 项目名称

## 1. 产品需求文档 (PRD)
### 1.1 项目概述
### 1.2 功能需求
### 1.3 用户故事
### 1.4 数据模型
### 1.5 非功能需求

## 2. 架构设计文档
### 2.1 技术架构
### 2.2 技术选型
### 2.3 目录结构
### 2.4 关键决策

## 3. API 设计文档
### 3.1 API 概览
### 3.2 接口详情

## 4. 开发指南
### 4.1 环境搭建
### 4.2 开发规范
"""


@agent_node("docs_writer")
async def docs_writer_node(state: AgentState) -> dict:
    """生成项目文档（PRD + 架构文档 + API 设计）"""
    llm = get_llm("docs")

    # RAG 检索文档编写规范
    rag_context = ""
    try:
        results = await rag_engine.retrieve("文档编写规范 PRD 模板", agent_type="docs", top_k=3, rerank_top_n=2)
        if results:
            rag_context = "\n\n".join(f"【参考】{r.source}: {r.content[:300]}" for r in results)
    except Exception as e:
        logger.debug("RAG 检索跳过", error=str(e))

    # 构建需求摘要
    req_text = ""
    if state.requirements_spec:
        spec = state.requirements_spec
        features = "\n".join(f"- {f.get('name', '')}: {f.get('description', '')}" for f in spec.features)
        stories = "\n".join(f"- 作为{s.get('role', '')}，我希望{s.get('action', '')}，以便{s.get('goal', '')}" for s in spec.user_stories)
        models = "\n".join(f"- {m.get('name', '')}: {', '.join(m.get('fields', []))}" for m in spec.data_models)
        rules = "\n".join(f"- {r}" for r in spec.business_rules)
        non_func = "\n".join(f"- {n}" for n in spec.non_functional)

        req_text = f"""
## 需求规格
- 项目名称: {spec.project_name}
- 复杂度: {spec.estimated_complexity}

### 功能列表
{features}

### 用户故事
{stories}

### 数据模型
{models}

### 业务规则
{rules}

### 非功能需求
{non_func}
"""
    else:
        req_text = f"\n## 用户需求\n{state.user_requirement}"

    # 构建架构摘要
    arch_text = ""
    if state.architecture_doc:
        arch = state.architecture_doc
        apis = "\n".join(f"- {a.get('method', '')} {a.get('path', '')}: {a.get('description', '')}" for a in arch.api_design)
        decisions = "\n".join(f"- {d}" for d in arch.key_decisions)

        arch_text = f"""
## 架构设计
- 架构模式: {arch.architecture_pattern}
- 技术栈: {arch.tech_stack}
- 目录结构: {arch.directory_structure}

### API 设计
{apis}

### 关键决策
{decisions}
"""

    prompt = f"""{DOCS_SYSTEM}

{req_text}

{arch_text}

## 参考知识
{rag_context if rag_context else "无参考知识"}

请生成完整的项目文档（Markdown 格式）。"""

    # 发射进度事件
    await event_bus.emit(state.project_id, {
        "event_type": "agent_thinking",
        "node": "docs_writer",
        "phase": "writing",
        "detail": {"message": "正在生成项目文档..."},
    })

    # 调用 LLM（内部处理，文档输出到文件而非聊天流）
    response = await llm.ainvoke(prompt)
    content = response.content

    logger.info("文档生成完成", length=len(content))

    return {
        "documentation": content,
        "current_phase": "docs_done",
        "messages": [{"role": "ai", "content": f"文档生成完成，共 {len(content)} 字符"}],
    }
