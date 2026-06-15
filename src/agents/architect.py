"""Architect Agent — 架构方案设计（基于已分析的需求规格）"""
from __future__ import annotations
import json
import structlog
from src.core.state import AgentState, ArchitectureDoc
from src.core.llm_router import get_llm
from src.core.rag_engine import rag_engine
from src.core.agent_utils import agent_node
from src.core.event_bus import event_bus

logger = structlog.get_logger()

# 架构模板库
ARCHITECTURE_TEMPLATES = {
    "crud_simple": {
        "pattern": "MVC + Repository",
        "layers": ["Controller", "Service", "Repository", "Entity"],
        "desc": "标准 CRUD 分层架构，适合简单实体管理",
    },
    "crud_complex": {
        "pattern": "MVC + Service Layer + DTO",
        "layers": ["Controller", "Service", "Manager", "Repository", "Entity", "DTO", "Mapper"],
        "desc": "多层架构，含 DTO 转换和 Manager 编排层",
    },
    "microservice": {
        "pattern": "微服务 + API Gateway",
        "layers": ["Gateway", "Service", "Repository", "Event", "Config"],
        "desc": "微服务架构，含网关和事件驱动",
    },
    "event_driven": {
        "pattern": "CQRS + Event Sourcing",
        "layers": ["Command", "Query", "EventHandler", "Aggregate", "Repository"],
        "desc": "命令查询分离，事件溯源",
    },
    "fullstack_vue": {
        "pattern": "FastAPI + Vue 3 SPA",
        "layers": ["API", "Service", "Repository", "Vue-Router", "Pinia-Store", "Components"],
        "desc": "前后端分离全栈架构",
    },
}

ARCHITECT_SYSTEM = """你是一个资深全栈架构师，负责根据需求规格设计系统架构。

## 职责
1. 根据需求规格选择合适的架构模式
2. 设计技术栈组合
3. 规划目录结构
4. 设计 API 接口
5. 做出关键技术决策

## 可选架构模板
{templates_desc}

## 输出格式（严格 JSON）
{{
    "tech_stack": {{"backend": "...", "frontend": "...", "database": "...", "cache": "...", "mq": "..."}},
    "architecture_pattern": "选定的架构模式",
    "directory_structure": "目录结构描述",
    "api_design": [
        {{
            "method": "GET/POST/PUT/DELETE",
            "path": "/api/xxx",
            "description": "说明",
            "request_body": "请求体描述",
            "response": "响应体描述"
        }}
    ],
    "key_decisions": ["决策1: 原因", "决策2: 原因"],
    "dependencies": ["依赖1", "依赖2"],
    "raw_design": "详细的架构设计文本说明"
}}

## 设计原则
- 优先选择成熟、社区活跃的框架
- 架构模式要匹配项目复杂度
- API 必须 RESTful 风格
- 考虑可扩展性和可维护性
"""


def _build_templates_desc() -> str:
    lines = []
    for name, tpl in ARCHITECTURE_TEMPLATES.items():
        lines.append(f"- **{name}**: {tpl['pattern']} — {tpl['desc']}")
    return "\n".join(lines)


def _build_tech_stack_hint(state: AgentState) -> str:
    """从用户需求或选项中推断技术栈约束"""
    tech_stack = getattr(state, "tech_stack_hint", None)
    if tech_stack and isinstance(tech_stack, dict) and any(tech_stack.values()):
        parts = []
        if tech_stack.get("backend"):
            parts.append(f"后端: {tech_stack['backend']}")
        if tech_stack.get("frontend"):
            parts.append(f"前端: {tech_stack['frontend']}")
        if tech_stack.get("database"):
            parts.append(f"数据库: {tech_stack['database']}")
        return "用户指定技术栈: " + ", ".join(parts)

    req = state.user_requirement.lower()
    backend_hint = ""
    if "spring" in req or "java" in req:
        backend_hint = "Spring Boot 3 + JDK 17"
    elif "fastapi" in req or "python" in req or "django" in req:
        backend_hint = "FastAPI/Python 3.11+"
    elif "express" in req or "node" in req or "next" in req:
        backend_hint = "Express/Node.js"

    frontend_hint = ""
    if "vue" in req:
        frontend_hint = "Vue 3"
    elif "react" in req:
        frontend_hint = "React"
    elif "angular" in req:
        frontend_hint = "Angular"

    db_hint = ""
    if "mysql" in req:
        db_hint = "MySQL"
    elif "postgres" in req or "pg" in req:
        db_hint = "PostgreSQL"
    elif "mongo" in req:
        db_hint = "MongoDB"
    elif "sqlite" in req:
        db_hint = "SQLite"

    if backend_hint or frontend_hint:
        parts = []
        if backend_hint:
            parts.append(f"后端: {backend_hint}")
        if frontend_hint:
            parts.append(f"前端: {frontend_hint}")
        if db_hint:
            parts.append(f"数据库: {db_hint}")
        elif backend_hint and ("python" in backend_hint.lower() or "fastapi" in backend_hint.lower()):
            parts.append("数据库: PostgreSQL")
        return "推断技术栈: " + ", ".join(parts)

    return "未指定技术栈，请根据需求自动选择最合适的组合"


@agent_node("architect")
async def architect_node(state: AgentState) -> dict:
    """架构设计：基于需求规格设计系统架构"""
    llm = get_llm("architecture")

    # RAG 检索架构模式和最佳实践
    rag_context = ""
    try:
        query = state.user_requirement
        if state.requirements_spec:
            query += " " + " ".join(f.get("name", "") for f in state.requirements_spec.features[:5])
        results = await rag_engine.retrieve(query, agent_type="architecture", top_k=5, rerank_top_n=3)
        if results:
            rag_context = "\n\n".join(
                f"【参考】{r.source}: {r.content[:400]}" for r in results
            )
    except Exception as e:
        logger.debug("RAG 检索跳过", error=str(e))

    # 构建需求摘要
    req_summary = ""
    if state.requirements_spec:
        spec = state.requirements_spec
        req_summary = f"""
## 需求摘要
- 项目名称: {spec.project_name}
- 功能点: {len(spec.features)} 个
- 用户故事: {len(spec.user_stories)} 个
- 数据模型: {len(spec.data_models)} 个
- 复杂度: {spec.estimated_complexity}

## 功能列表
{chr(10).join(f"- {f.get('name', '')}: {f.get('description', '')}" for f in spec.features[:10])}

## 业务规则
{chr(10).join(f"- {r}" for r in spec.business_rules[:5])}

## 非功能需求
{chr(10).join(f"- {n}" for n in spec.non_functional[:5])}
"""
    else:
        req_summary = f"\n## 用户需求\n{state.user_requirement}"

    prompt = f"""{ARCHITECT_SYSTEM.format(templates_desc=_build_templates_desc())}

{req_summary}

## 技术栈约束
{_build_tech_stack_hint(state)}

## 参考知识
{rag_context if rag_context else "无参考知识"}

请设计架构方案并输出 JSON。"""

    # 发射进度事件
    await event_bus.emit(state.project_id, {
        "event_type": "agent_thinking",
        "node": "architect",
        "phase": "designing",
        "detail": {"message": "正在设计系统架构..."},
    })

    # 流式调用 LLM，实时展示设计思路
    content = ""
    async for chunk in llm.astream(prompt):
        token = chunk.content if hasattr(chunk, "content") else str(chunk)
        if token:
            content += token
            await event_bus.emit(state.project_id, {
                "event_type": "agent_thinking_chunk",
                "node": "architect",
                "phase": "designing",
                "detail": {"delta": token},
            })

    try:
        from src.utils.json_parser import safe_parse_json
        data = safe_parse_json(content)
        if not data:
            raise json.JSONDecodeError("Parse failed", content, 0)
    except (json.JSONDecodeError, Exception):
        logger.warning("Architect JSON 解析失败")
        data = {
            "tech_stack": {},
            "architecture_pattern": "MVC",
            "directory_structure": "",
            "api_design": [],
            "key_decisions": [],
            "dependencies": [],
            "raw_design": content,
        }

    arch_doc = ArchitectureDoc(**data)

    logger.info(
        "架构设计完成",
        pattern=arch_doc.architecture_pattern,
        apis=len(arch_doc.api_design),
        decisions=len(arch_doc.key_decisions),
    )

    return {
        "architecture_doc": arch_doc.model_dump(),
        "current_phase": "architecture_done",
        "messages": [{"role": "ai", "content": f"架构设计完成：{arch_doc.architecture_pattern}，{len(arch_doc.api_design)} 个 API"}],
    }
