"""强类型 State — LangGraph 共享工作内存（对话式架构）"""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field


class RequirementsSpec(BaseModel):
    """需求规格说明书"""
    project_name: str = ""
    features: list[dict] = Field(default_factory=list)
    user_stories: list[dict] = Field(default_factory=list)
    data_models: list[dict] = Field(default_factory=list)
    business_rules: list[str] = Field(default_factory=list)
    non_functional: list[str] = Field(default_factory=list)
    estimated_complexity: str = "medium"
    clarification_questions: list[str] = Field(default_factory=list)
    raw_analysis: str = ""


class ArchitectureDoc(BaseModel):
    """架构方案文档"""
    tech_stack: dict = Field(default_factory=dict)
    architecture_pattern: str = ""
    directory_structure: str = ""
    api_design: list[dict] = Field(default_factory=list)
    key_decisions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    raw_design: str = ""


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

    # 需求分析产出
    requirements_spec: Optional[RequirementsSpec] = None

    # 架构设计产出
    architecture_doc: Optional[ArchitectureDoc] = None

    # 文档产出
    documentation: Optional[str] = None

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

    # 最终输出
    final_output: Optional[str] = None

    class Config:
        arbitrary_types_allowed = True
