# Day 30 — 结业：完整部署与答辩

> **阶段**：结业周 — 毕业交付  
> **学时**：8 小时（课件 2h + 答辩实战 5.5h + 结业仪式 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-29.md](./day-29.md)  
> **参考分支**：`cursor/dev-manual-zh-7af5`

---

## 学习目标

学完本日（完成 30 天培训）后，你应能够：

1. 对照 `cursor/dev-manual-zh-7af5` 交付完整 Agent Platform  
2. 独立完成 **15 分钟 Live Demo**：Console 全链路 + 测试 + 压测  
3. 通过 **10 项结业验收**（健康、Agent、RAG、任务、测试、覆盖率、Docker、Console、文档）  
4. 使用 Docker Compose 一键部署并讲解架构分层  
5. 撰写 1 页运维 **Runbook**，向他人讲解 [开发手册](../开发手册_中文版.md) 结构  

---

## 课前准备

- Day 27–29 验收项均已完成  
- 30 天 Git 提交历史清晰（建议 ≥ 20 次有意义 commit）  
- 演示环境：本机或云主机，端口 8000 可访问  
- 可选：`OPENAI_API_KEY` 用于真 Agent 演示；无 Key 可展示 mock/BM25 降级  
- 合并或检出结业参考分支：

```bash
git fetch origin
git checkout cursor/dev-manual-zh-7af5
# 或将自己的 training 分支 merge 到该基线
```

---

## 上午课件（2 小时）

### 第 1 节：30 天学习路径总复盘（0.75h）

#### 1.1 六阶段与三十天映射

| 阶段 | 天数 | 核心产出 |
|------|------|----------|
| Phase 1 架构与接口 | Day 1–5 | 分层、`Protocol`、目录职责 |
| Phase 2 核心与 LLM | Day 6–10 | 配置、鉴权、LiteLLM、熔断 |
| Phase 3 Agent 与工具 | Day 11–15 | LangGraph、`tools` 注册 |
| Phase 4 记忆与 RAG | Day 16–20 | Redis 记忆、混合检索 |
| Phase 5 API 与服务 | Day 21–25 | FastAPI、SSE、Service 层 |
| Phase 6 Console 平台 | Day 26–30 | SPA、全量测试、压测、结业 |

#### 1.2 架构终态

```mermaid
flowchart TB
    subgraph Client
        Browser[Console SPA /console/]
        Curl[curl / SDK]
    end
    Browser --> API[FastAPI src/api]
    Curl --> API
    API --> PLAT[src/platform]
    API --> SVC[src/service]
    SVC --> AG[src/agents]
    SVC --> RAG[src/rag]
    SVC --> MEM[src/memory]
    AG --> LLM[src/llm]
    AG --> TOOLS[src/tools]
    SVC --> INFRA[src/infrastructure]
    INFRA --> DB[(Postgres + pgvector)]
    INFRA --> REDIS[(Redis / ARQ)]
    PLAT --> LT[压测 / Pytest 编排]
```

#### 1.3 你应能脱口而出的 10 个包

`api`, `service`, `agents`, `tools`, `memory`, `rag`, `llm`, `core`, `infrastructure`, `platform` — 各一句职责。

---

### 第 2 节：结业验收十项详解（0.75h）

与 [培训课程 Day 30](../培训课程_30天_大模型开发小白.md#day-30--结业完整部署与答辩) 一致：

| # | 项目 | 命令 / 地址 | 通过标准 |
|---|------|-------------|----------|
| 1 | 依赖服务健康 | `curl localhost:8000/ready` | HTTP 200，`ready` 为 true |
| 2 | Agent 同步调用 | `POST /v1/agents/run` `stream=false` | 返回 `answer` JSON |
| 3 | Agent SSE 流式 | Console Agent 调试 | 事件流含 token/completed |
| 4 | RAG 入库 + 检索 | Console RAG 管理 | 上传成功，search 有结果或空列表合理 |
| 5 | 异步任务 + Worker | `POST /v1/agents/tasks` | Worker 消费，状态变更 |
| 6 | 全量测试 | `pytest tests/ -v` | **91+** passed，0 failed |
| 7 | 覆盖率 | `pytest tests/`（含 cov） | **≥ 80%** |
| 8 | Docker 部署 | `docker compose -f deploy/docker-compose.yml up` | API/DB/Redis healthy |
| 9 | Console 九模块 | http://localhost:8000/console/ | 概览/调试/API/测试/压测/RAG/任务/指标/设置 |
| 10 | 文档 | 讲解开发手册 | 能说明 §1–11 结构与 Phase 1–6 |

#### 2.1 验收命令速查

```bash
# 1. Ready
curl -s http://localhost:8000/ready | python -m json.tool

# 2. Agent 同步
curl -s -X POST http://localhost:8000/v1/agents/run \
  -H "Content-Type: application/json" \
  -d '{"message":"2+2=?","agent_type":"react","stream":false}' | python -m json.tool

# 6–7. 测试与覆盖率
pytest tests/ -v

# 8. Docker
docker compose -f deploy/docker-compose.yml up -d --build
docker compose -f deploy/docker-compose.yml ps
```

开发环境 Agent 可不带 Key；`APP_ENV=production` 时需：

```bash
-H "X-API-Key: your-key"
```

---

### 第 3 节：答辩结构与 Runbook（0.5h）

#### 3.1 推荐 Demo 脚本（15 分钟）

| 分钟 | 内容 |
|------|------|
| 0–2 | 项目背景 + 架构图（Client → API → Service → Agent/RAG） |
| 2–4 | `curl /ready`、`/health`；打开 Console **概览** |
| 4–7 | **Agent 调试** SSE + 简述 LangGraph |
| 7–9 | **RAG 管理** 上传 + 检索 |
| 9–11 | **测试中心** 一键 pytest；报 91+ / 80% |
| 11–13 | **压测中心** 或 CLI `load_test.py` 报告 |
| 13–15 | Docker 部署说明 + Q&A |

#### 3.2 Runbook 一页纸模板

```markdown
# Agent Platform 运维 Runbook

## 启动
docker compose -f deploy/docker-compose.yml up -d
python -m src.worker_main   # 异步任务

## 探针
- Liveness: GET /health
- Readiness: GET /ready

## 日志
docker compose logs -f api

## 回滚
docker compose pull && docker compose up -d --force-recreate api

##  on-call
- 503 LLM_CIRCUIT_OPEN → 等 60s 或清 Redis 熔断键
- DB 连接失败 → 检查 DATABASE_URL 与 Postgres pod
```

---

## 下午实战：结业答辩（5.5 小时）

### Step 1：环境终检（30 分钟）

```bash
cd $ROOT
source .venv/bin/activate
docker compose -f deploy/docker-compose.yml up -d
pytest tests/ -q
```

逐项勾选「结业验收十项」表格，截图存 `notes/graduation-evidence/`。

### Step 2：Console 全链路演示彩排（60 分钟）

按上午 Demo 脚本完整走一遍：

1. `/console/` 概览 — 组件延迟表  
2. Agent 流式 + 同步各一次  
3. API 探索 — 试用 `/v1/tools`  
4. 测试中心 — 触发 pytest  
5. 压测中心 — 小规模 10 并发 / 100 请求  
6. RAG 上传 + 搜索  
7. 任务提交（Worker 终端可见消费日志）  
8. 指标 — 打开 `/metrics`  
9. 设置 — 脱敏配置  

计时控制在 15 分钟内；卡顿处准备讲稿过渡。

### Step 3：Docker 部署答辩词（45 分钟）

```bash
docker compose -f deploy/docker-compose.yml down
docker compose -f deploy/docker-compose.yml up --build -d
```

讲解要点：

- `Dockerfile` 多阶段或单阶段构建  
- API 与 Worker 共享镜像、不同 CMD  
- Postgres `pgvector`、Redis 卷持久化  
- 端口映射：8000 → API  

可选 K8s：

```bash
kubectl apply -f deploy/k8s/deployment.yaml
```

### Step 4：代码.walkthrough（45 分钟）

评委/同学可能追问的路径，各准备 **1 分钟** 说明：

| 问题 | 引导文件 |
|------|----------|
| 请求如何进 Agent？ | `src/api/routes/agents.py` → `service/agent` |
| SSE 如何产生？ | `sse-starlette` + `AgentEvent` |
| RAG 混合检索？ | `src/rag/` hybrid / BM25 降级 |
| 测试如何 mock LLM？ | `tests/api/conftest.py` |
| Console 如何挂载？ | `src/api/main.py` StaticFiles |

### Step 5：正式答辩（60 分钟）

- Live Demo 15 分钟  
- 问答 10–20 分钟  
- 展示 Git 历史：`git log --oneline --graph -20`  

### Step 6：结业产出提交（30 分钟）

```bash
mkdir -p notes/graduation
# 放入：验收截图、Runbook、可选 demo 录屏链接
git add notes/graduation/
git commit -m "training: Day30 结业验收材料与 Runbook"
git push origin HEAD
```

**结业产出清单**：

- [ ] 30 天 Git 提交历史  
- [ ] 15 分钟演示（Live 或录屏）  
- [ ] 运维 Runbook 一页  
- [ ] 个人扩展计划（新工具 / Agent 图 / 模型接入）  

### Step 7：自我评估与后续学习（20 分钟）

在 `notes/graduation/reflection.md` 回答：

1. 最难的 3 个技术点是什么？如何克服的？  
2. Phase 1–6 中你最想继续深化的模块？  
3. 若上线真实用户，你还会加哪 3 项能力？（监控告警、限流、审计日志…）  

---

## 结业验收清单（10 项必勾）

- [ ] **1** `curl localhost:8000/ready` → 200  
- [ ] **2** Agent 同步 `POST /v1/agents/run` 成功  
- [ ] **3** Agent SSE 流式在 Console 可见事件  
- [ ] **4** RAG 上传 + 检索完成  
- [ ] **5** 异步任务 + Worker 消费  
- [ ] **6** `pytest tests/ -v` → 91+ passed  
- [ ] **7** 覆盖率 ≥ 80%  
- [ ] **8** Docker Compose 部署成功  
- [ ] **9** Console 九模块全部可用  
- [ ] **10** 能讲解开发手册 §1–11 与六阶段  

---

## 常见问题

**Q：答辩时测试失败？**  
A：提前 30 分钟再跑全量；答辩用已截图 + 解释失败用例非阻塞项（原则上应全绿）。

**Q：无 OpenAI Key Demo 尴尬？**  
A：诚实说明 BM25 / mock 路径；展示测试与 Console 架构价值。

**Q：与 `dev-manual-zh-7af5` 分支有冲突？**  
A：以手册验收为准；记录 diff，答辩说明你的增量改动。

**Q：Worker 未启动任务 pending？**  
A：第二终端 `python -m src.worker_main`；Runbook 写明依赖。

**Q：结业后往哪走？**  
A：扩展 `tools`、新 LangGraph 模式、接入企业 SSO、生产 K8s + CI/CD。

---

## 结业寄语

三十天你从 Python 环境、Git、Docker 出发，走过分层架构、LangGraph Agent、RAG 管道、FastAPI 服务，最终在 **Console SPA** 上完成开发—测试—压测—部署闭环。  
`cursor/dev-manual-zh-7af5` 不是终点，而是你维护企业 Agent 平台的起点。

---

## 课程资源索引

| 资源 | 路径 |
|------|------|
| 开发手册 | [docs/开发手册_中文版.md](../开发手册_中文版.md) |
| 架构说明 | [docs/architecture.md](../architecture.md) |
| 培训总纲 | [docs/培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md) |
| Console 静态页 | `src/api/static/console/` |
| 压测脚本 | `deploy/scripts/load_test.py` |
| API 测试 Fixture | `tests/api/conftest.py` |

---

**Day 30 完成标志**：十项验收全部通过、答辩 Demo 完成、Runbook 交付 — **恭喜结业。**
