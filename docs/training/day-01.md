# Day 01 — Python 环境与 Git 工作流

> **阶段**：开营准备  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：无  
> **下一天**：[day-02.md](./day-02.md)

---

## 学习目标

学完本日后，你应能够：

1. 在 Linux/macOS/Windows(WSL) 上创建 Python 3.11+ 虚拟环境并安装项目依赖  
2. 使用 Git 克隆仓库、创建分支、提交代码  
3. 用 Docker Compose 启动 Postgres + Redis  
4. 运行全量 `pytest` 作为学习基线  
5. 说出 `src/` 下 10 个一级包的职责  

---

## 课前准备

- 已安装：Python 3.11+、Git、Docker、curl  
- 终端可访问互联网（`pip install`）  
- 编辑器：VS Code 或 Cursor  

---

## 上午课件（3.5 小时）

### 第 1 节：Python 3.11 与类型注解（1.5h）

#### 1.1 为什么选 Python 3.11

- 本项目 `requires-python = ">=3.11"`（见 `pyproject.toml`）  
- 3.11 性能更好，且支持 `StrEnum`、`Self` 等现代语法  
- AI 生态（LangGraph、LiteLLM、FastAPI）均以 3.11+ 为主  

#### 1.2 本课必会语法

| 语法 | 用途 | 项目中示例 |
|------|------|-----------|
| `str \| None` | 可选类型 | `openai_api_key: str \| None` |
| `Protocol` | 接口契约 | `LLMProvider`、`RedisClient` |
| `dataclass` / Pydantic | 数据模型 | `ConversationTurn`、`Settings` |
| `async def` | 异步函数 | 几乎所有 I/O 层 |

**示例：类型注解**

```python
def greet(name: str, times: int = 1) -> str:
    return (f"Hello, {name}! ") * times
```

#### 1.3 虚拟环境原理

- **系统 Python**：全局包，易冲突  
- **venv**：项目隔离；激活后 `pip` 装进 `.venv/`  
- **可编辑安装** `pip install -e ".[dev]"`：改 `src/` 立即生效，无需重装  

#### 1.4 `pyproject.toml` 导读

```toml
[project]
name = "agent-platform"
requires-python = ">=3.11"
dependencies = [ "fastapi>=0.115.0", "langgraph>=0.2.0", ... ]

[project.optional-dependencies]
dev = [ "pytest>=8.3.0", "pytest-cov>=6.0.0", ... ]
```

- `dependencies`：运行必需  
- `dev`：测试与 lint，用 `".[dev]"` 安装  

---

### 第 2 节：Git 与项目结构（1.25h）

#### 2.1 Git 工作流

```text
main（稳定）
  └── cursor/phase1-...-7af5（功能分支）
         └── commit → push → Pull Request
```

- 课程中你的练习分支建议：`cursor/training-day01-<你的名字>-7af5`  
- 每天结束至少 1 次 commit，message 写清当天完成项  

#### 2.2 项目目录职责

| 目录 | 职责 |
|------|------|
| `src/api/` | HTTP 路由、依赖注入、Console 静态页 |
| `src/service/` | 业务编排（连接 Agent、Memory、RAG） |
| `src/agents/` | LangGraph 图与节点 |
| `src/tools/` | 工具注册与内置工具 |
| `src/memory/` | 短期/长期记忆 |
| `src/rag/` | 文档入库与检索 |
| `src/llm/` | LiteLLM 适配、重试、熔断 |
| `src/core/` | 配置、日志、异常、鉴权 |
| `src/infrastructure/` | DB、Redis、ARQ 队列 |
| `src/platform/` | Console 后端服务 |
| `tests/` | 单元与 API 集成测试 |
| `deploy/` | Docker / K8s / 压测脚本 |
| `docs/` | 架构、ADR、手册、培训 |

#### 2.3 架构一图（先记轮廓）

```mermaid
flowchart TB
    Client[浏览器 / curl] --> API[FastAPI api]
    API --> SVC[service 层]
    SVC --> AG[agents]
    SVC --> MEM[memory]
    SVC --> RAG[rag]
    AG --> LLM[llm]
    AG --> TOOLS[tools]
    SVC --> INFRA[infrastructure]
    INFRA --> DB[(Postgres)]
    INFRA --> REDIS[(Redis)]
```

---

### 第 3 节：Docker 与依赖服务（0.75h）

- **Postgres + pgvector**：长期记忆、RAG 向量  
- **Redis**：短期记忆、熔断状态、ARQ 队列  
- **Docker Compose**：一条命令拉起依赖，无需本机安装数据库  

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录 `Agent_RAG_EE/`（以下 `$ROOT`）

### Step 1：克隆仓库（10 分钟）

```bash
cd ~
git clone https://github.com/ab6539763/Agent_RAG_EE.git
cd Agent_RAG_EE
export ROOT=$(pwd)
```

### Step 2：创建虚拟环境（15 分钟）

```bash
python3 --version   # 必须 >= 3.11
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -U pip wheel
pip install -e ".[dev]"
```

**验证**：

```bash
python -c "import fastapi, langgraph, litellm; print('deps ok')"
```

### Step 3：配置环境变量（15 分钟）

```bash
cp .env.example .env
```

编辑 `.env`，至少保证：

```bash
APP_ENV=development
SECRET_KEY=dev-secret-key-change-in-production-32chars
ALLOWED_API_KEYS=["dev-local-key"]
# 可选，Day 9 再用
# OPENAI_API_KEY=sk-...
```

### Step 4：启动 Postgres + Redis（20 分钟）

```bash
docker compose -f deploy/docker-compose.yml up -d postgres redis
docker compose -f deploy/docker-compose.yml ps
```

等待 `healthy` 后测试：

```bash
docker compose -f deploy/docker-compose.yml exec postgres \
  psql -U postgres -d agent_platform -c "SELECT 1;"
```

### Step 5：运行测试基线（30 分钟）

```bash
pytest tests/ -q --tb=no
```

记录通过数量（结业目标 **91+**）。今天只需 **全绿**。

若失败：检查 Docker 是否运行、`.env` 是否存在、虚拟环境是否激活。

### Step 6：浏览源码树（45 分钟）

按顺序打开并各写 1 句注释（学习笔记）：

```bash
find src -maxdepth 2 -type d | sort
```

必读文件（只读）：

1. `src/main.py` — 入口  
2. `src/api/main.py` — `create_app()`  
3. `pyproject.toml` — 依赖  

### Step 7：Git 第一次提交（30 分钟）

```bash
git checkout -b cursor/training-day01-7af5
mkdir -p notes
echo "# Day01 学习笔记" > notes/day01.md
# 在 notes/day01.md 中画出空白架构图（Client→?→?→DB）
git add notes/day01.md
git commit -m "training: Day01 环境搭建与学习笔记"
```

### Step 8：启动 API 预览（可选，30 分钟）

```bash
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

另开终端：

```bash
curl -s http://localhost:8000/health | python -m json.tool
curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/docs
```

浏览器打开：http://localhost:8000/docs  

---

## 当日验收清单

- [ ] Python 3.11+，`pip install -e ".[dev]"` 成功  
- [ ] `.env` 已创建，`APP_ENV=development`  
- [ ] Postgres + Redis 容器 healthy  
- [ ] `pytest tests/ -q` 全部通过  
- [ ] 能说出 10 个 `src` 子包名称与职责  
- [ ] 学习笔记中有「请求路径」空白架构图  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：`asyncpg` 安装失败？**  
A：确保有 `build-essential`（Linux）或 Xcode CLI（macOS）；Windows 建议 WSL。

**Q：没有 OpenAI Key 能跑测试吗？**  
A：能。大部分测试 mock LLM；仅真机联调需要 Key。

**Q：Docker 端口冲突？**  
A：修改 `deploy/docker-compose.yml` 中 `5432:5432` 为 `5433:5432`，并同步改 `.env` 的 `DATABASE_URL`。

---

## 作业与复盘（0.5h）

1. 阅读 [开发手册 §1–3](../开发手册_中文版.md#1-项目概述)  
2. 在笔记中回答：什么是「分层架构」？为什么 `api` 不能直接 import `infrastructure` 的具体类？  
3. 预习明天：HTTP 状态码 200/401/503 各表示什么  

---

**Day 01 完成标志**：环境就绪、测试基线全绿、对项目地图有初步认识。
