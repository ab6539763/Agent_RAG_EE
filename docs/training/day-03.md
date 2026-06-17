# Day 03 — 架构设计与 ADR

> **阶段**：Phase 1 — 架构与接口定义  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-02.md](./day-02.md)  
> **下一天**：[day-04.md](./day-04.md)

---

## 学习目标

学完本日后，你应能够：

1. 解释 Agent Platform 的四层架构（api → service → domain → infrastructure）及 Core 横切层职责  
2. 阅读并概括 6 篇 ADR（001–006）的核心决策与取舍理由  
3. 使用 Mermaid 绘制「请求从 Client 到 LLM/Tools/DB」的数据流图  
4. 说出「依赖倒置」「端口-适配器」在本项目中的具体体现  
5. 在 `notes/` 中产出「架构一页纸」学习笔记，作为 Day 5 验收素材  
6. 对照 `docs/architecture.md` 找到 Phase 1 与 Phase 2 的边界  

---

## 课前准备

- 已完成 [Day 01](./day-01.md) 环境搭建，`pytest` 基线全绿  
- 已完成 [Day 02](./day-02.md) HTTP/FastAPI 入门，能访问 `/health`  
- 当前分支建议：`cursor/phase1-architecture-interfaces-7af5`  
- 编辑器已安装 Mermaid 预览插件（VS Code: Markdown Preview Mermaid Support）  

---

## 上午课件（3.5 小时）

### 第 1 节：分层架构与依赖规则（1.5h）

#### 1.1 为什么需要分层

企业级 Agent 平台要同时满足：**多团队协作**、**可测试**、**可替换基础设施**（如 pgvector → Milvus）。若没有明确边界，代码会退化成「大泥球」—— API 直接调 Redis、Agent 节点里写 SQL。

本项目采用 [ADR-001](../adr/001-layered-architecture.md) 定义的四层 + Core：

```text
api → service → domain → infrastructure
                  ↓
                 core
```

| 层级 | 目录 | 职责 | 禁止事项 |
|------|------|------|----------|
| API | `src/api/` | HTTP 协议、鉴权中间件、SSE 推送 | 不写业务编排、不直接访问 DB |
| Service | `src/service/` | 编排 Agent/Memory/RAG 完成用例 | 不解析 HTTP 细节 |
| Domain | `src/agents/` `src/tools/` `src/memory/` `src/rag/` `src/llm/` | Protocol/ABC + Pydantic 模型 | **禁止** import `infrastructure` 或 `api` |
| Infrastructure | `src/infrastructure/` | SQLAlchemy、Redis、ARQ、LiteLLM 适配 | **禁止** import `api` 或 `service` |
| Core | `src/core/` | 配置、日志、异常、安全、可观测性 | 被各层共享，无业务逻辑 |

#### 1.2 端口-适配器（六边形架构）

- **端口（Port）**：domain 层定义的 `Protocol` / `ABC`，如 `LLMProvider`、`RedisClient`  
- **适配器（Adapter）**：infrastructure 层的具体实现，如 `LiteLLMProvider`、`RedisClientImpl`  
- **好处**：单元测试用 Fake/Mock 实现端口，无需启动真实 DB/LLM  

```mermaid
flowchart LR
    subgraph domain [Domain 端口]
        LLM[LLMProvider]
        Redis[RedisClient]
    end
    subgraph infra [Infrastructure 适配器]
        LiteLLM[LiteLLMProvider]
        RedisImpl[RedisClientImpl]
    end
    LiteLLM -.->|实现| LLM
    RedisImpl -.->|实现| Redis
```

#### 1.3 阅读 `docs/architecture.md` 导读

按以下顺序精读（约 45 分钟）：

| 章节 | 重点问题 |
|------|----------|
| §1 系统概述 | 六大能力域分别解决什么问题？ |
| §2 分层架构 | `api → service → domain` 依赖方向画出来 |
| §3 核心数据流 | Agent SSE 流、RAG 流、异步任务状态机 |
| §4 模块设计 | 每个子系统的接口清单 |
| §8 接口定义索引 | Phase 1 产出物列表 |
| §9 后续阶段规划 | Phase 2 起要「写实现」 |

**关键摘录**（设计原则）：

1. 分层单向依赖  
2. 端口-适配器  
3. 全链路异步 `async/await`  
4. 外部依赖通过 DI 注入  
5. LLM 重试 + 熔断故障隔离  

---

### 第 2 节：ADR 架构决策记录（1.25h）

#### 2.1 什么是 ADR

**ADR（Architecture Decision Record）** 记录「我们做了什么架构选择、为什么、后果是什么」。  
新同事 onboarding 时先读 ADR，比读十万行代码更快建立共识。

模板结构：

```text
状态 → 背景 → 决策 → 理由 → 替代方案 → 后果
```

#### 2.2 六篇 ADR 速查表

| 编号 | 文件 | 核心决策 | 与你后续工作的关系 |
|------|------|----------|-------------------|
| ADR-001 | [001-layered-architecture.md](../adr/001-layered-architecture.md) | 四层 + Core，domain 不依赖 infra | 每天写代码前检查 import 方向 |
| ADR-002 | [002-langgraph-agent-orchestration.md](../adr/002-langgraph-agent-orchestration.md) | LangGraph StateGraph 编排 Agent | Day 13–15 实现三种图 |
| ADR-003 | [003-litellm-llm-abstraction.md](../adr/003-litellm-llm-abstraction.md) | LiteLLM 统一多模型 + 重试熔断 | Day 9–10 实现 `LiteLLMProvider` |
| ADR-004 | [004-memory-strategy.md](../adr/004-memory-strategy.md) | Redis 短期 + pgvector 长期 + 压缩 | Day 17–18 记忆模块 |
| ADR-005 | [005-rag-pipeline.md](../adr/005-rag-pipeline.md) | BM25 + 向量混合检索 + 重排 | Day 19–20 RAG 管道 |
| ADR-006 | [006-async-task-queue.md](../adr/006-async-task-queue.md) | ARQ 异步长任务 + 人工审批 | Day 25+ 任务队列 |

#### 2.3 ADR-001 深度走读

**背景**：企业平台需长期演进、多团队协作。  
**决策**：domain 只含抽象与模型；infrastructure 实现端口。  
**后果（正面）**：domain 可独立单测；换 Milvus 只加 adapter。  
**后果（代价）**：interface + implementation 两套代码；新增外部依赖须先定义 Protocol。

**思考题**：为什么 `service` 层不可省略？  
**参考答案**：若 API 直接编排 domain，路由文件会膨胀，且 HTTP 细节与业务逻辑耦合，难以复用（如 Console 与 REST 共用同一 service）。

#### 2.4 ADR-003 与 ADR-004 关联

```text
用户消息 → Memory.load_context() → Agent → LLM (LiteLLM)
                ↑                              ↓
         Redis 短期轮次              RetryPolicy + CircuitBreaker
         pgvector 长期检索                    ↓
                                    失败时熔断状态存 Redis
```

---

### 第 3 节：架构图示与 Phase 1 边界（0.75h）

#### 3.1 部署架构（开发环境）

来自 `docs/architecture.md` §7.1：

```text
┌──────────┐  ┌──────────┐  ┌──────────────┐
│   API    │  │  Worker  │  │  Postgres    │
│  :8000   │  │  (ARQ)   │  │  + pgvector  │
└────┬─────┘  └────┬─────┘  └──────┬───────┘
     └─────────────┼───────────────┘
                   │
              ┌────┴─────┐
              │  Redis   │
              └──────────┘
```

#### 3.2 Phase 1 vs Phase 2 边界

| 阶段 | 产出 | 是否含实现逻辑 |
|------|------|----------------|
| **Phase 1**（本周） | `docs/architecture.md` + ADR + `src/` 接口文件 | 仅 Protocol/ABC/Pydantic，**无**具体 I/O |
| **Phase 2**（下周） | `core` 配置日志异常 + `infrastructure` DB/Redis + `llm` 适配 | 可运行、可单测 |

Phase 1 的「完成标志」：**能讲清架构、能读接口、能画数据流**——不要求 LLM 真调用。

#### 3.3 SSE 事件类型预览

Agent 执行时 API 推送的事件（Phase 5 实现，今天先记名字）：

```json
{"event": "step", "data": {"node": "think", "content": "..."}}
{"event": "tool_call", "data": {"name": "search", "args": {...}}}
{"event": "token", "data": {"content": "Hello"}}
{"event": "error", "data": {"code": "LLM_TIMEOUT", "message": "..."}}
{"event": "done", "data": {"run_id": "...", "usage": {...}}}
```

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录（以下 `$ROOT`）

### Step 1：切换到 Phase 1 分支（10 分钟）

```bash
cd $ROOT
git fetch origin
git checkout cursor/phase1-architecture-interfaces-7af5
git pull --rebase
```

确认关键文档存在：

```bash
ls docs/architecture.md docs/adr/*.md
```

### Step 2：精读 architecture.md 并标注（45 分钟）

```bash
mkdir -p notes
cp docs/architecture.md notes/architecture-annotated.md
```

在 `notes/architecture-annotated.md` 中，为以下章节各写 **1 段自己的话** 摘要：

- §2.1 依赖规则  
- §3.1 Agent 执行流  
- §4.2 LLM 适配层  
- §4.5 记忆系统  

### Step 3：通读 6 篇 ADR 并写摘要卡（60 分钟）

为每篇 ADR 创建摘要（模板）：

```markdown
## ADR-00X 标题
- **决策**：一句话
- **理由**：最多 2 条
- **我不认同/有疑问**：可选 1 条
```

保存到 `notes/adr-summary.md`。

示例（ADR-004）：

```markdown
## ADR-004 双层记忆
- **决策**：Redis 存最近 20 轮，pgvector 存语义检索，超 15 轮触发 LLM 压缩
- **理由**：兼顾对话连贯与跨会话召回；控制 token 成本
- **疑问**：压缩摘要质量如何监控？（architecture.md §10 待确认）
```

### Step 4：绘制「架构一页纸」（50 分钟）

在 `notes/day03-architecture-one-pager.md` 中包含：

1. **分层图**（Mermaid flowchart）  
2. **Agent 执行时序图**（简化版 sequenceDiagram）  
3. **10 个核心接口名称**（从 architecture.md §8 抄录并用自己的话注释）  

Mermaid 起点模板：

```mermaid
flowchart TB
    Client[浏览器/curl] --> API[FastAPI src/api]
    API --> SVC[src/service]
    SVC --> AG[src/agents]
    SVC --> MEM[src/memory]
    AG --> LLM[src/llm]
    AG --> TOOLS[src/tools]
    SVC --> INFRA[src/infrastructure]
    INFRA --> DB[(Postgres+pgvector)]
    INFRA --> REDIS[(Redis)]
```

### Step 5：依赖规则自查练习（30 分钟）

扫描 `src/` 下 Python 文件的 import（只读，不改代码）：

```bash
# 检查 domain 层是否违规 import infrastructure
rg "from src\.infrastructure" src/agents src/tools src/memory src/rag src/llm || echo "domain 层无 infra import ✓"

# 列出各包对外暴露的主要接口文件
find src -name "*.py" -path "*/llm/*" -o -path "*/memory/*" -o -path "*/tools/*" | head -20
```

在笔记中回答：**若 `src/agents/graph.py` 直接 `from src.infrastructure.redis.impl import RedisClientImpl`，违反了哪条规则？**

### Step 6：对照接口索引填表（35 分钟）

根据 `docs/architecture.md` §8，填写表格到 `notes/interface-index.md`：

| 包 | 关键接口 | 主要方法（各写 2 个） | 实现阶段 |
|----|----------|----------------------|----------|
| `llm` | `LLMProvider` | `acomplete`, `astream` | Phase 2 |
| `tools` | `ToolRegistry` | `register`, `execute` | Phase 3 |
| `memory` | `ShortTermMemory` | `add_turn`, `get_recent_turns` | Phase 4 |
| `infrastructure` | `DatabaseSessionFactory` | `session`, `dispose` | Phase 2 |

### Step 7：Git 提交（20 分钟）

```bash
git add notes/
git commit -m "training: Day03 架构与 ADR 学习笔记"
```

---

## 当日验收清单

- [ ] 能白板讲解四层架构及依赖方向（无循环依赖）  
- [ ] `notes/adr-summary.md` 含 6 篇 ADR 摘要  
- [ ] `notes/day03-architecture-one-pager.md` 含分层图 + 时序图  
- [ ] 能说出 ADR-003 为什么选择 LiteLLM 而非自研适配器  
- [ ] 能说出 ADR-004 中 Redis 与 pgvector 各自存储什么  
- [ ] 完成 `interface-index.md` 至少 8 行  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：`architecture.md` 与 ADR 内容重复，读哪个？**  
A：先读 `architecture.md` 建立全局视图，再读 ADR 理解「为什么这样选」。architecture 是地图，ADR 是决策日志。

**Q：Phase 1 只有接口没有实现，如何验证我理解正确？**  
A：用笔记中的数据流图，口头 walkthrough 一次「用户发消息 → Agent 调 LLM → 写记忆」；Day 5 会与代码 diff 对照。

**Q：Mermaid 图在 GitHub 上能渲染吗？**  
A：能。GitHub Markdown 原生支持 Mermaid；本地用 VS Code 预览插件。

---

## 作业与复盘（0.5h）

1. 重读 [ADR-002 LangGraph](../adr/002-langgraph-agent-orchestration.md)，预习 ReAct / Planner / Multi-Agent 三种模式（Day 13 会实现）  
2. 在笔记中回答：**如果未来要把向量库从 pgvector 换成 Milvus，需要改哪些层、哪些文件？**（提示：端口-适配器）  
3. 预习明天：[day-04.md](./day-04.md) 将精读 `LLMProvider`、`ToolRegistry`、`MemoryStore` 接口源码  

---

**Day 03 完成标志**：手里有一份「架构一页纸」，能向同事解释 Agent Platform 为什么这样分层、关键 ADR 决策是什么。
