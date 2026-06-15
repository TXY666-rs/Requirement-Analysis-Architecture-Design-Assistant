"""项目相关 Schema"""
from typing import Optional
from pydantic import BaseModel, Field


class GenerateRequest(BaseModel):
    requirement: str = Field(min_length=10, max_length=10000)
    project_name: str = Field(min_length=1, max_length=128, default="generated")
    tech_stack: Optional[dict] = None
    options: dict = Field(default_factory=dict)
    parallel_execution: bool = False
    confirmation_config: Optional[dict] = None


class GenerateResponse(BaseModel):
    project_id: str
    status: str
    stream_url: str = ""


class ResumeRequest(BaseModel):
    project_id: str
    feedback: str


class ProjectListParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    status: Optional[str] = None
    search: Optional[str] = None
    sort_by: str = "created_at"
    sort_order: str = "desc"


class ProjectListItem(BaseModel):
    project_id: str
    project_name: str
    requirement_summary: Optional[str] = None
    tech_stack: dict = {}
    file_count: int = 0
    status: str = "unknown"
    success: bool = False
    duration_seconds: float = 0
    created_at: Optional[str] = None
    completed_at: Optional[str] = None
    tags: list[str] = []
    total_tokens: int = 0


class PaginatedProjectList(BaseModel):
    projects: list[ProjectListItem]
    total: int
    page: int
    page_size: int


class ConfirmRequest(BaseModel):
    action: str = Field(pattern="^(approve|revise|skip)$")
    feedback: Optional[str] = None
