# Day 05 — Phase 1 验收与第一周复盘

> **阶段**：Phase 1 — 架构与接口定义（收官）  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-04.md](./day-04.md)  
> **下一天**：[day-06.md](./day-06.md)

---

## 学习目标

学完本日后，你应能够：

1. 使用 `git diff` 审查 Phase 1 分支相对 `main` 的变更范围与文件清单  
2. 独立绘制**完整**架构图：Client → API → Service → Agent → LLM/Tools/Memory → Infrastructure  
3. 向他人讲解 6 篇 ADR 的核心决策（各 1 分钟）  
4. 完成 Phase 1 验收清单，确认无循环依赖、接口索引完整  
5. 总结第一周学习成果，列出 Phase 2 待实现模块优先级  
6. 将 Day 1 留下的「空白架构图」填满，形成可交付的 `notes/week1-recap.md`  

---

## 课前准备

- Day 01–04 笔记齐全：`notes/day03-architecture-one-pager.md`、`notes/interface-checklist.md` 等  
- 本地 `pytest tests/ -q` 仍全绿（Phase 1 不破坏基线）  
- 分支：`cursor/phase1-architecture-interfaces-7af5`  
- 可选：准备 5 分钟口头汇报提纲（结对互评用）  

---

## 上午课件（3.5 小时）

### 第 1 节：代码审查与 Phase 1 范围（1.5h）

#### 1.1 什么是 Phase 1 交付物

根据 `docs/architecture.md` §9：

| 交付物 | 路径 | 验收标准 |
|--------|------|----------|
| 架构设计文档 | `docs/architecture.md` | 分层、数据流、模块设计完整 |
| ADR 决策记录 | `docs/adr/001-*.md` … `006-*.md` | 6 篇状态为「已接受」 |
| 领域接口定义 | `src/agents/` `src/tools/` `src/memory/` `src/rag/` `src/llm/` | ABC/Protocol + Pydantic，无业务实现 |
| Core 接口骨架 | `src/core/config.py` 等 | Settings 与异常体系定义 |
| Infrastructure 接口 | `src/infrastructure/database.py` `redis_client.py` | Protocol 定义 |

**不在 Phase 1 范围**：`LiteLLMProvider` 真实调用、DB migration、LangGraph 图编译。

#### 1.2 用 Git 审查变更

```bash
# 查看 Phase 1 分支改了哪些文件
git diff main...HEAD --stat

# 仅看 docs 与 src 接口层
git diff main...HEAD -- docs/ src/llm/provider.py src/tools/registry.py
```

审查清单：

| 检查项 | 命令/方法 | 期望 |
|--------|-----------|------|
| domain 不 import infra | `rg "from src\.infrastructure" src/agents src/llm src/memory src/tools src/rag` | 无匹配 |
| 接口有 docstring | 人工 spot check | 公共方法有 Args/Returns/Raises |
| 测试仍通过 | `pytest tests/ -q` | 全绿 |

#### 1.3 代码审查文化

好的 PR 审查问题：

- 这个 import 是否违反 ADR-001？  
- 新异常是否继承 `AgentPlatformError` 并设置 `ErrorCode`？  
- 接口方法是否 `async`（I/O 边界）？  

---

### 第 2 节：完整数据流与架构图（1.25h）

#### 2.1 填满 Day 1 空白架构图

**HTTP 同步路径**（健康检查）：

```text
curl → FastAPI /health → 无 DB 依赖 → 200 OK
curl → FastAPI /ready  → 检查 DB + Redis → 200/503
```

**Agent SSE 路径**（Phase 5 完整实现，今天画全链路）：

```mermaid
sequenceDiagram
    participant C as Client
    participant API as src/api
    participant SVC as src/service
    participant AG as src/agents
    participant LLM as src/llm
    participant T as src/tools
    participant M as src/memory

    C->>API: POST /v1/agents/run (SSE)
    API->>SVC: run_agent(request)
    SVC->>M: load_context(session_id)
    M-->>SVC: ConversationContext
    loop LangGraph
        SVC->>AG: astream(state)
        AG->>LLM: acomplete / astream
        LLM-->>AG: message / tool_calls
        opt tool_calls
            AG->>T: execute(name, args)
            T-->>AG: ToolResult
        end
        AG-->>API: AgentEvent
        API-->>C: SSE data
    end
    SVC->>M: save_turn(session_id, turn)
    API-->>C: event done
```

#### 2.2 三层「记忆」在图中的位置

```text
ShortTermMemory (Redis)  ← 当会话 recent turns
LongTermMemory (pgvector) ← 跨轮语义检索
MemoryCompressor (LLM)    ← 超阈值摘要（Phase 4）
```

#### 2.3 第一周知识地图

| Day | 主题 | 产出物 |
|-----|------|--------|
| 1 | 环境、Git、Docker | pytest 基线、目录职责 |
| 2 | HTTP、FastAPI | `/health`、`/docs` |
| 3 | 架构、ADR | 架构一页纸、ADR 摘要 |
| 4 | 领域接口 | 接口清单表 |
| 5 | Phase 1 验收 | 完整架构图、周报 |

---

### 第 3 节：Phase 2 预习路线图（0.75h）

#### 3.1 下周要「写实现」的模块

| 优先级 | 模块 | 文件 | Day |
|--------|------|------|-----|
| P0 | asyncio 基础 | 练习脚本 | Day 6 |
| P0 | 配置/日志/异常 | `src/core/config.py` `logging.py` `exceptions.py` | Day 7 |
| P0 | DB + Redis | `src/infrastructure/db/session.py` `redis/impl.py` | Day 8 |
| P0 | LiteLLM | `src/llm/litellm_provider.py` | Day 9 |
| P0 | 重试熔断 | `src/llm/retry.py` `circuit_breaker.py` | Day 10 |

分支预告：`cursor/phase2-core-infrastructure-llm-7af5`

#### 3.2 Phase 1 → Phase 2 衔接点

```text
Phase 1: LLMProvider (ABC) ──定义合同──▶ Phase 2: LiteLLMProvider (实现)
Phase 1: RedisClient (Protocol) ────────▶ Phase 2: RedisClientImpl
Phase 1: DatabaseSessionFactory ────────▶ Phase 2: AsyncDatabaseSessionFactory
```

---

## 下午实战手册（4 小时）

### Step 1：Phase 1 diff 审查（30 分钟）

```bash
cd $ROOT
git fetch origin
git checkout cursor/phase1-architecture-interfaces-7af5

# 变更统计
git diff main...HEAD --stat | tail -20

# 新增文档列表
git diff main...HEAD --name-only -- docs/
```

将结果摘要写入 `notes/phase1-diff-review.md`（改了 N 个文件、docs 新增几篇）。

### Step 2：依赖规则自动化检查（20 分钟）

```bash
# domain 层违规 import
rg "from src\.(infrastructure|api|service)" src/agents src/tools src/memory src/rag src/llm && echo "FAIL" || echo "PASS"

# infrastructure 不 import api/service
rg "from src\.(api|service)" src/infrastructure && echo "FAIL" || echo "PASS"
```

两项均 `PASS` 则记录在验收清单。

### Step 3：绘制完整架构图（60 分钟）

创建 `notes/week1-architecture-final.md`，必须包含：

1. **分层组件图**（flowchart）  
2. **Agent SSE 时序图**（sequenceDiagram）  
3. **RAG 检索简图**（来自 architecture.md §3.2）  
4. **异步任务状态机**（来自 ADR-006）  

对照 Day 1 空白图，用不同颜色标出「本周新理解」的部分。

### Step 4：ADR 口头答辩练习（40 分钟）

为每篇 ADR 写 **3 句电梯演讲** 到 `notes/adr-elevator-pitch.md`：

```markdown
## ADR-001
我们采用四层架构，domain 不依赖基础设施，这样换数据库不用改 Agent 逻辑。
代价是多一套接口文件，但长期维护更划算。
```

结对或自问自答，每篇控制在 60 秒内。

### Step 5：接口完整性交叉检查（40 分钟）

对照 `docs/architecture.md` §8 与 `notes/interface-checklist.md`：

```bash
# 快速列出各包下的主要 py 文件
find src/llm src/tools src/memory src/agents src/rag src/core src/infrastructure -name "*.py" | sort
```

缺失项补入 checklist；标记「仅接口 / 已有实现」。

### Step 6：pytest 基线复验（20 分钟）

```bash
source .venv/bin/activate
pytest tests/ -q --tb=line
```

记录通过数（目标：与 Day 1 一致，全绿）。若有失败，查是否 Docker 未启动。

### Step 7：第一周复盘文档（50 分钟）

撰写 `notes/week1-recap.md`：

```markdown
# 第一周复盘

## 我掌握了什么
- ...

## 仍不清楚的
- ...

## Phase 2 个人目标
- Day 6: ...
- Day 10: ...

## 架构图链接
- [最终架构图](./week1-architecture-final.md)
```

### Step 8：Git 提交与周报（20 分钟）

```bash
git add notes/
git commit -m "training: Day05 Phase1 验收与第一周复盘"
```

---

## 当日验收清单

### Phase 1 结业检查（必须全部打勾）

- [ ] 能讲解 6 篇 ADR 核心决策（每篇 ≤ 1 分钟）  
- [ ] `week1-architecture-final.md` 含分层图 + Agent 时序图  
- [ ] 架构图无 api→infrastructure 直连、无循环依赖  
- [ ] `interface-checklist.md` 与 architecture.md §8 一致  
- [ ] `git diff main...HEAD` 审查笔记已完成  
- [ ] 依赖规则自动化检查 PASS  
- [ ] `pytest tests/ -q` 全绿  
- [ ] `week1-recap.md` 已撰写  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：Phase 1 没有可运行的 LLM，算「完成」吗？**  
A：算。Phase 1 目标是架构共识与接口合同；可运行 LLM 是 Phase 2（Day 9）目标。

**Q：`git diff main...HEAD` 与 `git diff main HEAD` 区别？**  
A：三点语法 `main...HEAD` 显示分支分叉后的变更，适合 PR 审查；两点包含 main 上后续提交。

**Q：第一周感觉接口太多记不住？**  
A：先记三条主线：`LLMProvider`（模型）、`ToolRegistry`（工具）、`ShortTermMemory/LongTermMemory`（记忆），其余按模块查阅索引表。

---

## 作业与复盘（0.5h）

1. 休息半天或复习薄弱点（async 概念、Git diff）  
2. 阅读 Python asyncio 官方文档「Coroutines and Tasks」第一章（预习 Day 6）  
3. 确认 `.env` 与 Docker Postgres/Redis 仍可用——Day 8 会连真实 DB  

---

**Day 05 完成标志**：Phase 1 验收清单全部打勾，手里有一份完整的「Agent Platform 架构与接口地图」，准备好进入 Phase 2 编码。
