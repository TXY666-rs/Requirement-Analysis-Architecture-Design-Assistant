"""需求分析 Agent — 将自然语言需求拆解为结构化规格"""
from __future__ import annotations
import json
import structlog
from src.core.state import AgentState, RequirementsSpec
from src.core.llm_router import get_llm
from src.core.rag_engine import rag_engine
from src.core.agent_utils import agent_node
from src.core.event_bus import event_bus

logger = structlog.get_logger()

REQUIREMENTS_SYSTEM = """你是一个资深产品经理兼需求分析师，负责将用户的自然语言需求拆解为结构化的需求规格。

## 职责
1. 理解用户的核心需求和业务目标
2. 拆解功能点、用户故事、数据模型
3. 识别非功能需求（性能、安全、可用性）
4. 发现需求中的模糊点，生成澄清问题
5. 评估需求复杂度

## 输出格式（严格 JSON）
{
    "project_name": "项目名称",
    "features": [
        {
            "name": "功能名称",
            "description": "功能描述",
            "priority": "high/medium/low",
            "acceptance_criteria": ["验收标准1", "验收标准2"]
        }
    ],
    "user_stories": [
        {
            "role": "用户角色",
            "action": "操作",
            "goal": "目标",
            "priority": "high/medium/low"
        }
    ],
    "data_models": [
        {
            "name": "模型名称",
            "fields": ["字段1", "字段2"],
            "relationships": ["关系描述"]
        }
    ],
    "business_rules": ["业务规则1", "业务规则2"],
    "non_functional": ["非功能需求1", "非功能需求2"],
    "estimated_complexity": "low/medium/high",
    "clarification_questions": ["澄清问题1", "澄清问题2"],
    "raw_analysis": "详细的需求分析文本"
}

## 分析原则
- 从用户角度思考，不要过度技术化
- 识别隐含需求（用户没说但可能需要的）
- 保持需求的可测试性
- 为后续架构设计提供足够的信息
"""


@agent_node("requirements_agent")
async def requirements_agent_node(state: AgentState) -> dict:
    """需求分析：将自然语言需求拆解为结构化规格"""
    try:
        return await _requirements_agent_impl(state)
    except Exception as e:
        logger.error("requirements_agent_node 执行失败", error=str(e))
        return {
            "requirements_spec": {
                "project_name": state.project_name or "未命名项目",
                "features": [],
                "user_stories": [],
                "data_models": [],
                "business_rules": [],
                "non_functional": [],
                "estimated_complexity": "medium",
                "clarification_questions": [],
                "raw_analysis": f"需求分析失败: {str(e)[:200]}",
            },
            "current_phase": "requirements_failed",
            "messages": [{"role": "ai", "content": f"需求分析失败: {str(e)[:200]}"}],
        }


async def _requirements_agent_impl(state: AgentState) -> dict:
    """需求分析实现"""
    llm = get_llm("requirements")

    # RAG 检索相关知识（需求模板、行业最佳实践）
    rag_context = ""
    try:
        results = await rag_engine.retrieve(
            state.user_requirement,
            agent_type="requirements",
            top_k=5,
            rerank_top_n=3,
        )
        if results:
            rag_context = "\n\n".join(
                f"【参考】{r.source}: {r.content[:500]}" for r in results
            )
    except Exception as e:
        logger.debug("RAG 检索跳过", error=str(e))

    # 构建对话历史
    chat_context = ""
    if state.chat_history:
        recent = state.chat_history[-6:]  # 最近 3 轮对话
        chat_context = "\n".join(
            f"{msg.get('role', 'user')}: {msg.get('content', '')}" for msg in recent
        )

    # 构建 prompt
    prompt = f"""{REQUIREMENTS_SYSTEM}

## 用户需求
{state.user_requirement}

## 对话历史
{chat_context if chat_context else "无对话历史"}

## 参考知识
{rag_context if rag_context else "无参考知识"}

## 技术栈偏好
{json.dumps(state.tech_stack_hint, ensure_ascii=False) if state.tech_stack_hint else "无特定偏好"}

请分析需求并输出 JSON 格式的需求规格。"""

    # 发射进度事件
    await event_bus.emit(state.project_id, {
        "event_type": "agent_thinking",
        "node": "requirements_agent",
        "phase": "analyzing",
        "detail": {"message": "正在分析需求，拆解功能点..."},
    })

    # 调用 LLM（内部处理，不直接向前端流式输出原始 JSON）
    response = await llm.ainvoke(prompt)
    content = response.content

    # 解析 JSON
    try:
        from src.utils.json_parser import safe_parse_json
        data = safe_parse_json(content)
        if not data:
            raise ValueError("JSON 解析失败")
    except Exception:
        logger.warning("需求分析 JSON 解析失败，使用原始文本")
        data = {
            "project_name": state.project_name or "未命名项目",
            "features": [],
            "user_stories": [],
            "data_models": [],
            "business_rules": [],
            "non_functional": [],
            "estimated_complexity": "medium",
            "clarification_questions": [],
            "raw_analysis": content,
        }

    spec = RequirementsSpec(**data)

    logger.info(
        "需求分析完成",
        features=len(spec.features),
        user_stories=len(spec.user_stories),
        complexity=spec.estimated_complexity,
    )

    return {
        "requirements_spec": spec.model_dump(),
        "current_phase": "requirements_done",
        "project_name": spec.project_name or state.project_name,
        "messages": [{"role": "ai", "content": f"需求分析完成：{len(spec.features)} 个功能点，{len(spec.user_stories)} 个用户故事"}],
    }
