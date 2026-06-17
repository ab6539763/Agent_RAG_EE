# Day 28 — 全量测试与覆盖率（Phase 6）

> **阶段**：Phase 6 — 质量验收  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-27.md](./day-27.md)  
> **下一天**：[day-29.md](./day-29.md)

---

## 学习目标

学完本日后，你应能够：

1. 运行 `pytest tests/ -v` 并达到 **91+** 用例全部通过  
2. 解读覆盖率报告，确保 `src` 核心包 **≥ 80%**（`pyproject.toml` 已配置 `--cov-fail-under=80`）  
3. 说明 `tests/conftest.py` 与 `tests/api/conftest.py` 的分工  
4. 使用 `TestAppContainer` + `AsyncClient` 编写 API 集成测试的思路  
5. 在 Console **测试中心** 触发 Pytest 并读懂输出  

---

## 课前准备

- 虚拟环境已安装 `".[dev]"`（含 `pytest`, `pytest-cov`, `pytest-asyncio`）  
- Docker 中 Postgres + Redis 可选（大部分测试 mock 基础设施）  
- 已阅读 `pyproject.toml` 的 `[tool.pytest.ini_options]` 段  

---

## 上午课件（3.5 小时）

### 第 1 节：测试金字塔与本项目布局（1h）

#### 1.1 目录结构

```text
tests/
├── conftest.py              # 全局：settings、InMemoryRedis
├── core/                    # 配置、鉴权、异常、可观测性
├── llm/                     # LiteLLM、重试、熔断
├── agents/                  # LangGraph 图与消息
├── tools/                   # 工具注册表
├── memory/                  # Redis 短期记忆、压缩
├── rag/                     # 解析、分块、混合检索
├── service/                 # AgentService 编排
├── api/                     # HTTP 路由集成测试
│   ├── conftest.py          # TestAppContainer、mock 服务、client
│   ├── test_health.py
│   ├── test_agents.py
│   ├── test_rag.py
│   ├── test_tools.py
│   └── test_platform.py
└── platform/                # PlatformConsoleService 单测
```

#### 1.2 测试分层

| 层级 | 位置 | 特点 |
|------|------|------|
| 单元测试 | `core/`, `llm/`, `rag/`… | 快速、无真实 DB |
| 服务测试 | `service/`, `agents/` | mock LLM / 外部 I/O |
| API 集成 | `tests/api/` | `httpx.AsyncClient` + ASGI 传输 |
| 平台服务 | `tests/platform/` | 测试运行器、压测编排逻辑 |

#### 1.3 结业数字

| 指标 | 目标 | 配置位置 |
|------|------|----------|
| 用例数 | **91+** | `tests/` 下 `test_*` 函数 |
| 通过率 | 100% | 0 failures |
| 覆盖率 | **≥ 80%** | `pyproject.toml` `cov-fail-under=80` |

覆盖包：`core`, `llm`, `agents`, `tools`, `memory`, `rag`, `api`, `service`, `platform`。

---

### 第 2 节：`tests/conftest.py` 全局 Fixture（1h）

#### 2.1 Settings 隔离

```python
@pytest.fixture(autouse=True)
def _clear_settings_cache() -> None:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
```

每个测试前后清空 `lru_cache`，避免环境变量串扰。

#### 2.2 `settings` fixture

```python
@pytest.fixture
def settings() -> Settings:
    os.environ["SECRET_KEY"] = "test-secret-key-for-unit-tests-32chars"
    os.environ["ALLOWED_API_KEYS"] = '["test-api-key"]'
    os.environ["APP_ENV"] = "development"
    return get_settings()
```

- 确定性密钥，不依赖本机 `.env`  
- `APP_ENV=development` 与 Console 免登录一致  

#### 2.3 `InMemoryRedis`

自研异步 Redis mock：支持 `get/set`, `hget/hset`, `lpush/lrange` 等。

- 记忆模块、熔断状态测试无需真 Redis  
- 比 `fakeredis` 更轻，只实现项目用到的命令  

---

### 第 3 节：`tests/api/conftest.py` 深度导读（1.5h）

#### 3.1 为何单独一份 API conftest

API 测试需要 **完整应用容器**，但又要 **mock 业务服务**（不调真 LLM）。

#### 3.2 Mock 服务三件套

| Fixture | Mock 内容 |
|---------|-----------|
| `mock_agent_service` | `stream()` 产出 `AgentEvent`；`run()` 返回 `AgentRunResult` |
| `mock_rag_service` | `upload_document`, `search`, `list_documents` |
| `mock_task_service` | `submit`, `get_status` → `TaskResponse` |

`mock_agent_service` 中 `stream` 为 async generator：

```python
async def stream(*_args, **_kwargs) -> AsyncIterator[AgentEvent]:
    yield AgentEvent.run_started(run_id, "react")
    yield AgentEvent.token(run_id, "Hello from agent")
    yield AgentEvent.run_completed(run_id, TokenUsage(), 10.0)
```

#### 3.3 `TestAppContainer`

```python
@dataclass
class TestAppContainer(AppContainer):
    async def startup(self) -> None: return None
    async def shutdown(self) -> None: return None
```

测试跳过真实 DB/Redis 连接生命周期。

#### 3.4 `test_container` 组装

- `infra`：`MagicMock` + 真实 `JWTAuthenticator`, `PlatformHealthChecker`, `PrometheusMeter`  
- `services`：注入三个 mock service  
- `platform_service`：`PlatformConsoleService`（测试 Console 后端）  

#### 3.5 HTTP 客户端 fixture

```python
@pytest.fixture
async def client(settings, test_container) -> AsyncIterator[AsyncClient]:
    app = create_app(settings=settings, container=test_container)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
```

- **不启动 TCP 端口**：直接 ASGI 内存调用，速度快  
- `base_url="http://test"`：路径写 `/health` 即可  

#### 3.6 `production_client` 与 `auth_headers`

- `production_client`：临时把 `app_env` 设为 `PRODUCTION`，验证鉴权中间件  
- `auth_headers`：`{"X-API-Key": "test-api-key"}`  

---

## 下午实战手册（4 小时）

### Step 1：全量测试基线（30 分钟）

```bash
cd $ROOT
source .venv/bin/activate
pytest tests/ -q --tb=no
```

记录输出末尾：`XXX passed`。目标 **≥ 91**。

若有失败：

```bash
pytest tests/ -v --tb=short -x
```

`-x` 遇首个失败即停，便于定位。

### Step 2：覆盖率报告（45 分钟）

```bash
pytest tests/ -v --cov=src --cov-report=term-missing
```

或依赖默认 `addopts`（已在 `pyproject.toml` 配置多包 cov）：

```bash
pytest tests/
```

关注：

- `TOTAL` 行是否 **≥ 80%**  
- `Missing` 列：哪些行未覆盖（多为 `if __debug__` 或极端分支）  

生成 HTML 报告（可选）：

```bash
pytest tests/ --cov=src --cov-report=html
open htmlcov/index.html   # macOS；Linux 用 xdg-open
```

截图 `TOTAL` 行存档，作为结业材料。

### Step 3：分模块跑测（40 分钟）

```bash
pytest tests/core/ -v
pytest tests/llm/ -v
pytest tests/agents/ -v
pytest tests/api/ -v
pytest tests/platform/ -v
```

在笔记中填写每目录用例数，理解哪层测试最多。

### Step 4：精读一个 API 测试（30 分钟）

打开 `tests/api/test_agents.py`，回答：

1. 用了哪个 client fixture？  
2. 流式测试如何断言 SSE？  
3. 是否传 `auth_headers`？为什么？  

再打开 `tests/api/test_platform.py`，看 Console 后端 `/platform/tests` 如何被测。

### Step 5：Console 测试中心（30 分钟）

1. 启动 API，打开 http://localhost:8000/console/ → **测试中心**  
2. 路径填 `tests`，勾选 coverage  
3. 点击「运行 Pytest」，等待轮询完成  
4. 对比终端结果与 UI 显示：`passed` / `failed` / `coverage_percent`  

理解：UI 调用的是 `POST /platform/tests/run`，由 `PlatformConsoleService` 子进程执行 pytest。

### Step 6：修复一个失败用例（练习，45 分钟）

若你本地有失败（或讲师注入的临时 bug）：

1. `pytest tests/api/test_health.py -v` 定位  
2. 读 traceback 到源码  
3. 最小改动修复，**不要**为覆盖率删除断言  
4. 再跑全量确认全绿  

```bash
git add -A
git commit -m "training: Day28 修复 xxx 测试"
```

### Step 7：`production_client` 实验（20 分钟）

```bash
pytest tests/api/test_agents.py -v -k "auth"
```

观察 production 环境下无 Key 是否 401；带 `auth_headers` 是否 200。

---

## 当日验收清单

- [ ] `pytest tests/ -v` 全绿，用例数 **≥ 91**  
- [ ] 覆盖率 **≥ 80%**，`cov-fail-under` 未报错  
- [ ] 能解释 `tests/conftest.py` 与 `tests/api/conftest.py` 区别  
- [ ] 能说出 `client` fixture 如何用 `ASGITransport` 测 FastAPI  
- [ ] Console 测试中心成功跑完一次并记录覆盖率  
- [ ] 笔记中有各 `tests/` 子目录用例数量表  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：`Coverage failure: total of 79%`？**  
A：查看 `term-missing` 标红文件；优先补 `api/routes` 或 `platform/service` 分支测试，勿盲目 `# pragma: no cover`。

**Q：`asyncpg` 相关测试失败？**  
A：多数 API 测试不需真 DB；若集成测试连接失败，检查 Docker 与 `DATABASE_URL`。

**Q：`pytest-asyncio` 报错 event loop？**  
A：确认 `asyncio_mode = "auto"` 在 `pyproject.toml`；异步测试函数用 `async def test_...`。

**Q：Console 测试中心一直 running？**  
A：全量 pytest 可能需 1–3 分钟；看 API 日志；路径勿写错。

**Q：mock_agent_service 与真 LLM 测试关系？**  
A：默认全 mock；真 Key 联调不属于 CI 必选项。

---

## 作业与复盘（0.5h）

1. 阅读 [开发手册 §9 测试与质量](../开发手册_中文版.md#9-测试与质量)  
2. 在笔记中画一张 fixture 依赖图：`settings` → `test_container` → `client`  
3. 预习明天：`deploy/scripts/load_test.py` 参数与 P95 含义  

---

**Day 28 完成标志**：91+ 测试全绿、覆盖率 ≥ 80%，理解 API 测试 fixture 体系。
