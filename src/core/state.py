"""强类型 State — LangGraph 共享工作内存（对话式架构）

v3 重构：从「结构化流水线」改为「对话式 ReAct Agent」。
- 用统一的 artifacts 字典存放阶段性产出（需求/架构/最终Prompt，均为 Markdown）
- confirmed_phases 记录用户已确认的阶段，用于混合式中断逻辑
"""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field


class AgentState(BaseModel):
    """LangGraph 共享状态（对话式架构）"""
    # 项目信息
    project_id: str = ""
    project_name: str = ""
    user_requirement: str = ""
    user_id: str = ""
    created_at: str = ""
    updated_at: str = ""

    # 对话历史（同时存储 HumanMessage/AIMessage/ToolMessage 的 dict 形式）
    messages: list[dict] = Field(default_factory=list)
    chat_history: list[dict] = Field(default_factory=list)
    # artifacts: type -> Markdown 文本
    #   - "requirements":  需求分析结论
    #   - "architecture":  架构设计方案
    #   - "final_prompt":  最终生成的项目 Prompt（交付物）
    artifacts: dict = Field(default_factory=dict)

    # 已确认的阶段（用户明确 OK 后加入，用于混合式中断避免重复提问）
    confirmed_phases: list[str] = Field(default_factory=list)

    # 控制流
    current_phase: str = "pending"
    errors: list[str] = Field(default_factory=list)

    # 人工介入
    human_feedback: Optional[str] = None
    human_approved: bool = False

    # 技术栈偏好
    tech_stack_hint: Optional[dict] = None

    # 用户上传的文档（解析后作为上下文参考）
    uploaded_docs: list[dict] = Field(default_factory=list)

    # Agent 执行轨迹
    agent_trace: list[dict] = Field(default_factory=list)

    # 旧轮次压缩摘要（上下文压缩后保留的关键信息）
    compressed_summary: Optional[str] = None

    # 最近一次上下文指标快照
    context_metrics: Optional[dict] = None

    # 最终输出
    final_output: Optional[str] = None

    class Config:
        arbitrary_types_allowed = True
