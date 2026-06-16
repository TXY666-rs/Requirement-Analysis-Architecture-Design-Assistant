# 🏗️ Requirement Analysis & Architecture Design Assistant

> **需求分析与架构设计助手** — 基于 LangGraph 多 Agent 协作，将自然语言需求转化为结构化需求文档与架构设计方案。

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com/)
[![Vue](https://img.shields.io/badge/Vue-3.5-4FC08D.svg)](https://vuejs.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-orange.svg)](https://langchain-ai.github.io/langgraph/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## ✨ 核心价值

让开发者从 **模糊的想法** 到 **清晰的需求文档 + 可落地的架构设计**，填补"想清楚要做什么"这一最关键的阶段。

```
输入想法 → 对话式 ReAct Agent 需求分析 → 用户确认 → Agent 架构设计 → 生成可执行 Prompt
```

### 🎯 设计亮点（v3 重构）

- **对话式架构**：认知过程（需求分析/架构设计）不再是工具黑盒，而是 Agent 在对话流里的自然 Markdown 输出
- **单一 ReAct Agent**：替代旧版三个独立 Agent（需求/架构/文档），用统一的工具集完成全流程
- **混合式中断**：Agent 在需求确认/架构拍板前必须 `ask_user`，避免理解偏差
- **内联问答面板**：前端自动解析问题选项，用户一键选择或自定义输入
- **artifacts 上下文注入**：已固化的产出注入 system 提示，根治重复分析问题
- **最终 Prompt 输出**：生成可直接喂给 Codex / Claude Code 的单一项目 Prompt

---

## 🧠 架构概览

```
┌─────────────────────────────────────────────────────────┐
│                  用户需求（自然语言描述）                      │
└──────────────────────────┬──────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────┐
│              LangGraph ReAct Agent 对话引擎                │
│                                                          │
│   ┌──────────────────────────────────────────────┐      │
│   │         统一 ReAct Agent（对话式架构师）          │      │
│   │                                                │      │
│   │  工具集：                                       │      │
│   │  • save_artifact  — 固化阶段性产出               │      │
│   │  • search_knowledge — 检索知识库                │      │
│   │  • ask_user       — 向用户提问/确认             │      │
│   │  • finalize_prompt — 生成最终项目 Prompt         │      │
│   └──────────────────────────────────────────────┘      │
│              │                                           │
│              └───────────┬───────────────────────┘       │
│              ┌───────────┴───────────────────┐           │
│              │  Hybrid RAG 检索               │           │
│              │ (BM25 + Vector + RRF)          │           │
│              └───────────────────────────────┘           │
└──────────────────────────┬──────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────┐
│              📋 需求分析 (Markdown)                        │
│              🏗️ 架构设计 (Markdown)                        │
│              📝 最终项目 Prompt (可直接喂给 Codex)           │
└─────────────────────────────────────────────────────────┘
```

### 工作流程

1. **理解需求** — Agent 复述需求，识别核心功能、用户角色、关键场景
2. **澄清确认** — 调用 `ask_user` 工具一次性询问模糊信息（仅限一轮）
3. **需求分析** — 在对话中流式输出完整需求分析，调用 `save_artifact` 固化
4. **架构设计** — 基于确认的需求，流式输出架构方案并固化
5. **生成 Prompt** — 调用 `finalize_prompt` 整合需求与架构，生成可喂给 Codex/Claude Code 的单一项目 Prompt

### 核心组件

| 组件 | 技术栈 | 说明 |
|------|--------|------|
| **Agent 引擎** | LangGraph + ReAct 模式 | 对话式架构师，工具调用，人机交互循环 |
| **工具集** | save_artifact / ask_user / finalize_prompt | 固化产出、用户确认、生成最终 Prompt |
| **混合检索** | ChromaDB + BM25 + RRF | 向量检索 + 关键词检索融合排序，辅助 Agent 决策 |
| **后端服务** | FastAPI + SQLAlchemy + Redis | 异步 REST API，JWT 鉴权，SSE 实时事件 |
| **前端界面** | Vue 3 + Vite + Element Plus | 对话式交互，内联问答面板，实时进度 |

---

## 🛠️ 技术栈

### 后端
- **Web 框架**: FastAPI 0.115+
- **Agent 框架**: LangGraph 0.2+, LangChain 0.3+
- **数据库**: PostgreSQL 16 + SQLAlchemy 2.0 (async)
- **缓存**: Redis 7
- **向量数据库**: ChromaDB
- **LLM**: OpenAI API / Anthropic Claude API
- **加密**: Fernet (cryptography)
- **迁移**: Alembic

### 前端
- **框架**: Vue 3.5 (Composition API + `<script setup>`)
- **构建**: Vite 5 + TypeScript 5.5
- **UI 库**: Element Plus 2.8
- **状态管理**: Pinia
- **路由**: Vue Router 4
- **代码高亮**: highlight.js
- **Markdown**: markdown-it

### 基础设施
- **容器化**: Docker + Docker Compose
- **监控**: Prometheus + OpenTelemetry
- **CI/CD**: GitHub Actions

---

## 🚀 快速开始

### 前提条件

- Python 3.11+
- Node.js 20+
- PostgreSQL 16
- Redis 7

### 1. 克隆项目

```bash
git clone https://github.com/TXY666-rs/Requirement-Analysis-Architecture-Design-Assistant.git
cd Requirement-Analysis-Architecture-Design-Assistant
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填入你的 API Key 等配置
```

关键配置项：

| 变量 | 说明 | 必填 |
|------|------|------|
| `DATABASE_URL` | PostgreSQL 连接地址 | ✅ |
| `REDIS_URL` | Redis 连接地址 | ✅ |
| `OPENAI_API_KEY` | OpenAI / 兼容 API Key | ✅ |
| `ANTHROPIC_API_KEY` | Anthropic API Key | ❌ |
| `ENCRYPTION_KEY` | 加密密钥（`Fernet.generate_key()`） | ✅ |
| `JWT_SECRET_KEY` | JWT 签名密钥 | ✅ |

### 3. 安装依赖

```bash
# 后端
pip install -e ".[dev]"

# 前端
cd frontend && npm install && cd ..
```

### 4. 初始化数据库

```bash
# 启动 PostgreSQL 和 Redis（如使用 Docker）
docker-compose up -d postgres redis

# 运行数据库迁移
python scripts/init_db.py

# 注入知识库种子数据
python scripts/seed_knowledge.py
```

### 5. 启动服务

```bash
# 启动后端（开发模式）
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# 启动前端（另一个终端）
cd frontend && npm run dev
```

访问 http://localhost:5173 进入前端界面，API 文档在 http://localhost:8000/docs。

### 🐳 Docker 一键启动

```bash
docker-compose up -d
```

---

## 📁 项目结构

```
.
├── src/                        # 后端源码
│   ├── agents/                 # Agent 工具集（save_artifact / ask_user / finalize_prompt）
│   ├── core/                   # 核心模块
│   │   ├── graph.py            # LangGraph ReAct Agent 对话引擎
│   │   ├── rag_engine.py       # 混合检索引擎（BM25 + Vector + RRF）
│   │   ├── llm_router.py       # LLM 路由分发
│   │   ├── auth.py             # JWT 鉴权
│   │   ├── database.py         # 数据库连接
│   │   ├── state.py            # Agent 共享状态（artifacts 字典）
│   │   └── ...
│   ├── models/                 # SQLAlchemy 数据模型
│   ├── repositories/           # 数据访问层
│   ├── routers/                # FastAPI 路由
│   ├── schemas/                # Pydantic 请求/响应模型
│   ├── services/               # 业务逻辑层
│   ├── utils/                  # 工具函数
│   └── main.py                 # 应用入口
├── frontend/                   # 前端源码
│   ├── src/
│   │   ├── api/                # API 调用封装
│   │   ├── components/         # 通用组件（含 AskUserPanel 内联问答）
│   │   ├── composables/        # 组合式函数
│   │   ├── router/             # 路由配置
│   │   ├── stores/             # Pinia 状态管理
│   │   ├── styles/             # 全局样式 & 设计系统
│   │   ├── types/              # TypeScript 类型
│   │   └── views/              # 页面视图
│   └── package.json
├── alembic/                    # 数据库迁移脚本
├── data/raw/                   # 知识库种子数据
├── monitoring/                 # 监控配置
├── scripts/                    # 工具脚本
├── tests/                      # 测试
├── docker-compose.yml          # Docker 编排
├── Dockerfile                  # Docker 镜像构建
└── pyproject.toml              # 项目配置 & 依赖
```

---

## 🔐 安全提醒

以下文件包含敏感信息，**已配置 .gitignore 永不提交**：

| 文件 | 内容 | 风险 |
|------|------|------|
| `.env` | API Key、数据库密码 | ⚠️ 密钥泄露 |
| `.encryption_key` | Fernet 加密密钥 | ⚠️ 数据解密 |
| `.claude/` | Claude AI 本地配置 | ⚠️ 权限信息 |
| `.playwright-cli/` | 浏览器日志 & 页面快照 | ⚠️ 敏感页面数据 |
| `chroma_db/` | 向量数据库持久化 | ⚠️ 知识库数据 |

首次部署时务必：
1. 修改 `.env` 中所有默认密码和占位 Key
2. 生成新的 `ENCRYPTION_KEY`：`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
3. 生成新的 `JWT_SECRET_KEY`：`python -c "import secrets; print(secrets.token_urlsafe(32))"`

---

## 🧪 测试

```bash
# 运行所有测试
python -m pytest tests/ -v

# 带覆盖率报告
python -m pytest tests/ -v --cov=src --cov-report=term-missing
```

---

## 📄 API 文档

启动后端后访问：

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

主要端点：

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health` | 健康检查 |
| `POST` | `/api/v2/auth/login` | 用户登录 |
| `POST` | `/api/v2/projects/generate` | 启动需求分析 & 架构设计 |
| `GET` | `/api/v2/projects/{id}` | 获取项目详情 |
| `GET` | `/api/v2/projects/{id}/stream` | SSE 实时进度流 |
| `POST` | `/api/v2/projects/{id}/message` | 发送用户消息（ask_user 回复） |
| `POST` | `/api/v2/knowledge/upload` | 上传知识文档 |
| `POST` | `/api/v2/models` | 配置模型 |

---

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

---

## 📜 License

MIT License
