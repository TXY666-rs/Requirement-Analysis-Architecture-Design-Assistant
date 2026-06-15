# syntax=docker/dockerfile:1

# ============ Stage 1: 构建阶段 ============
FROM python:3.12-slim AS builder

WORKDIR /build

# 配置国内镜像源
RUN sed -i 's|deb.debian.org|mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources

# 系统构建依赖（缓存挂载 + 锁模式防并发冲突）
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ && \
    rm -rf /var/lib/apt/lists/*

RUN pip config set global.index-url https://mirrors.aliyun.com/pypi/simple/ && \
    pip config set global.trusted-host mirrors.aliyun.com

# 先复制依赖清单，利用 Docker 层缓存：pyproject.toml 没变时整个依赖层直接跳过
COPY pyproject.toml .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip wheel --wheel-dir=/build/wheels .

# ============ Stage 2: 运行阶段 ============
FROM python:3.12-slim

WORKDIR /app

# 安装 wheel（不需要 gcc/g++，大幅缩小镜像 + 安装极快）
COPY --from=builder /build/wheels /tmp/wheels
RUN pip install --no-cache-dir --no-index /tmp/wheels/*.whl 2>/dev/null; \
    pip install --no-cache-dir /tmp/wheels/*.whl && \
    rm -rf /tmp/wheels

# 应用代码（仅代码变更时才重建此层）
COPY . .

# 创建非 root 用户
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
