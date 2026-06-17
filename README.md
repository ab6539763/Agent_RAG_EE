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
| Phase 6 | ✅ 完成 | 可视化 Console 开发测试运维平台 |

## 文档

- **[从 0 到 1 开发手册（中文版）](docs/开发手册_中文版.md)** ← 推荐从这里开始
- **[30 天大模型开发培训课程（零基础）](docs/培训课程_30天_大模型开发小白.md)** ← 边学边做，30 天交付完整平台
- **[每日详细课件 Day 01–30](docs/training/README.md)** ← 分步代码实现手册
- [整体架构设计](docs/architecture.md)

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

## 架构与设计文档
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

### 可视化 Console

```bash
uvicorn src.main:app --reload
# 浏览器打开 http://localhost:8000/console/  即可，开发环境免登录
```

一个页面搞定：Agent 调试、API 探索、跑测试、压测、RAG、任务管理。

生产环境（`APP_ENV=production`）需在请求头携带 `X-API-Key`（配置在 `ALLOWED_API_KEYS`）。

### 模型 Key（可选，仅 Agent/RAG 推理需要）

在 `.env` 里配置即可，Console 不用管：

```bash
OPENAI_API_KEY=sk-...          # OpenAI 模型 + Embedding
ANTHROPIC_API_KEY=sk-ant-...   # Claude（可选）
LLM_DEFAULT_MODEL=openai/gpt-4o-mini
```

未配置模型 Key 时，Console 仍可用，Agent 推理会失败，RAG 自动降级为关键词检索。

## Phase 6 实现概览

### 可视化 Console
- `/console/` — Web 管理界面（概览、Agent 调试、API 探索、测试/压测中心等）
- `/platform/*` — Console 后端 API
- 开发环境免登录，打开即用

## 启动与部署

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

