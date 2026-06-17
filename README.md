# Agent Platform

企业级 AI Agent 编排平台，支持多 Agent 协作、工具调用、记忆管理、RAG 检索和异步任务队列。

## 当前进度

| 阶段 | 状态 | 说明 |
|------|------|------|
| Phase 1 | ✅ 完成 | 架构设计文档 + 核心模块接口定义 |
| Phase 2 | ✅ 完成 | core + infrastructure + llm 适配层实现 |
| Phase 3 | ✅ 完成 | agents (LangGraph) + tools 系统 |
| Phase 4 | ✅ 完成 | memory + rag 管道 |
| Phase 5 | ✅ 完成 | api 层 + SSE + 测试 + 部署 |

## 项目结构

```
agent-platform/
├── src/
│   ├── api/            # 路由、中间件、依赖注入
│   ├── service/        # 业务编排层
│   ├── agents/         # LangGraph 图定义、节点、状态
│   ├── tools/          # 工具注册中心与内置工具
│   ├── memory/         # 记忆抽象与实现
│   ├── rag/            # 检索管道
│   ├── llm/            # 模型适配层
│   ├── core/           # 配置、日志、异常、安全
│   └── infrastructure/ # 数据库、Redis、队列客户端
├── tests/
├── deploy/
├── docs/
│   ├── architecture.md # 整体架构设计
│   └── adr/            # 架构决策记录
└── pyproject.toml
```

## 文档

- [整体架构设计](docs/architecture.md)
- [ADR-001: 分层架构](docs/adr/001-layered-architecture.md)
- [ADR-002: LangGraph 编排](docs/adr/002-langgraph-agent-orchestration.md)
- [ADR-003: LiteLLM 适配](docs/adr/003-litellm-llm-abstraction.md)
- [ADR-004: 记忆策略](docs/adr/004-memory-strategy.md)
- [ADR-005: RAG 管道](docs/adr/005-rag-pipeline.md)
- [ADR-006: ARQ 任务队列](docs/adr/006-async-task-queue.md)

## 技术栈

- Python 3.11+ / FastAPI / Pydantic v2 / SQLAlchemy 2.0 (async)
- LangGraph / LiteLLM
- PostgreSQL + pgvector / Redis / ARQ
- structlog / OpenTelemetry / Prometheus

## 快速开始

```bash
cp .env.example .env
# 编辑 .env 填入必要配置

pip install -e ".[dev]"

# 运行单元测试
pytest tests/ -v
```

## Phase 3 实现概览

### Agent 编排 (LangGraph)
- `ReActGraph` — think → act → observe 循环
- `PlannerExecutorGraph` — 规划 → 逐步执行 → 综合
- `MultiAgentGraph` — Supervisor 调度 Researcher / Writer
- `DefaultAgentGraphFactory` — 图单例缓存与统一入口

### 工具系统
- `DefaultToolRegistry` — 动态注册、权限校验、审计日志
- 内置工具：`calculator`、`current_time`、`echo`

## Phase 4 实现概览

### 记忆系统
- `RedisShortTermMemory` — 会话轮次存储（Redis List + TTL）
- `PgVectorLongTermMemory` — 向量语义检索（pgvector）
- `LLMMemoryCompressor` — 超长上下文自动摘要压缩
- `DefaultMemoryManager` — 双层记忆编排与上下文组装

### RAG 管道
- `TextDocumentParser` + `RecursiveTextChunker` — 文档解析与分块
- `PgVectorRetriever` + `PostgresBM25Retriever` — 向量 + 全文检索
- `DefaultHybridRetriever` — RRF 融合
- `CompositeReranker` — 多信号重排序
## Phase 5 实现概览

### API 层
- `create_app()` — FastAPI 应用工厂，生命周期管理
- `/health`, `/ready`, `/metrics` — 健康检查与 Prometheus 指标
- `/v1/agents/run` — Agent 执行（SSE 流式 / JSON 同步）
- `/v1/agents/tasks/*` — 异步任务提交、查询、审批、取消
- `/v1/rag/*` — 文档上传、检索、列表
- `/v1/tools` — 工具列表与动态注册
- API Key + JWT 认证，统一异常处理

### Service 层
- `DefaultAgentService` — 记忆加载、Prompt 防护、流式执行、指标记录
- `DefaultRAGService` — RAG 管道编排
- `DefaultTaskService` — ARQ 异步任务管理

### 部署
- `deploy/Dockerfile` — 容器镜像
- `deploy/docker-compose.yml` — API + Worker + Postgres + Redis
- `deploy/k8s/deployment.yaml` — Kubernetes 部署清单

### 可视化 Console 平台

访问 **http://localhost:8000/console/** 打开综合开发测试管理平台：

| 模块 | 功能 |
|------|------|
| 概览 | 健康状态、组件监控、功能导航 |
| Agent 调试 | SSE 流式执行、同步执行 |
| API 探索 | OpenAPI 端点列表与试用 |
| 测试中心 | 一键运行 Pytest、查看覆盖率 |
| 压测中心 | 配置并发压测、查看 RPS/延迟 |
| RAG 管理 | 文档上传、检索测试 |
| 任务管理 | 异步任务提交 |
| 指标监控 | Prometheus 指标摘要 |

Console API 需要 `platform:access` 权限（API Key 默认已包含）。


```bash
# API 服务
uvicorn src.main:app --host 0.0.0.0 --port 8000

# ARQ Worker
python -m src.worker_main

# Docker Compose
docker compose -f deploy/docker-compose.yml up
```

### K8s 部署与压测

```bash
# 完整 K8s 栈（含 Postgres/Redis/API/Worker）
kubectl apply -f deploy/k8s/deployment.yaml

# 一键部署 + 压测（kind 不可用时自动回退到 Docker 拓扑模拟）
bash deploy/scripts/k8s-deploy-test.sh

# 仅 Docker 拓扑模拟 + 压测
bash deploy/scripts/docker-stack-test.sh

# 自定义压测
python3 deploy/scripts/load_test.py \
  --base-url http://127.0.0.1:8000 \
  --api-key k8s-loadtest-api-key \
  --concurrency 100 \
  --requests 5000
```

