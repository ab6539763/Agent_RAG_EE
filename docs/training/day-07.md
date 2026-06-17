# Day 07 — 配置、日志与异常（Core 层）

> **阶段**：Phase 2 — Core + 基础设施 + LLM  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-06.md](./day-06.md)  
> **下一天**：[day-08.md](./day-08.md)

---

## 学习目标

学完本日后，你应能够：

1. 使用 `pydantic-settings` 从 `.env` 加载 `Settings`，理解 `get_settings()` 单例模式  
2. 逐步阅读并实现/验证 `src/core/config.py`、`exceptions.py`、`logging.py` 的设计意图  
3. 配置 `LOG_LEVEL=DEBUG` 并观察 structlog 结构化输出与敏感字段脱敏  
4. 抛出并序列化 `AgentPlatformError` 子类，理解 `ErrorCode` 与 HTTP status 映射  
5. 列出项目 **15+** 环境变量及其含义  
6. 说明为何 infrastructure 层应接收 `Settings` 注入而非直接 `os.environ`  

---

## 课前准备

- `.env` 已从 `.env.example` 复制（Day 01）  
- 熟悉 Pydantic `BaseModel` 与 `Field` 校验  
- 分支建议：`cursor/phase2-core-infrastructure-llm-7af5`  
- Docker 非必须（今日侧重 core 层，无 DB 强依赖）  

---

## 上午课件（3.5 小时）

### 第 1 节：统一配置 Settings（1.5h）

#### 1.1 为什么需要集中配置

| 反模式 | 问题 |
|--------|------|
| 各处 `os.getenv("REDIS_URL")` | 默认值分散、难以测试、 typo 无提示 |
| 硬编码连接串 | 环境切换困难、密钥泄露风险 |

本项目在 `src/core/config.py` 用 **单一 `Settings` 类** 管理全部配置，通过 DI 传递。

#### 1.2 `Settings` 结构导读

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
```

| 配置块 | 字段示例 | 环境变量 |
|--------|----------|----------|
| Application | `app_name`, `app_env`, `log_level` | `APP_NAME`, `APP_ENV`, `LOG_LEVEL` |
| API | `api_host`, `api_port`, `cors_origins` | `API_HOST`, `CORS_ORIGINS` |
| Security | `secret_key`, `allowed_api_keys` | `SECRET_KEY`, `ALLOWED_API_KEYS` |
| PostgreSQL | `database_url`, `database_pool_size` | `DATABASE_URL` |
| Redis | `redis_url`, `redis_session_ttl` | `REDIS_URL` |
| LLM | `llm_default_model`, `openai_api_key` | `LLM_DEFAULT_MODEL`, `OPENAI_API_KEY` |
| LLM Resilience | `llm_retry_max_attempts`, `llm_circuit_breaker_threshold` | 同名大写 |
| Agent / RAG / ARQ / OTel | 见源码 | 见 `.env.example` |

#### 1.3 列表类型解析

`cors_origins` 与 `allowed_api_keys` 使用 `NoDecode` + 自定义 validator：

```python
@field_validator("cors_origins", "allowed_api_keys", mode="before")
@classmethod
def parse_list_from_str(cls, value: object) -> list[str]:
    if isinstance(value, str):
        if value.startswith("["):
            return json.loads(value)
        return [item.strip() for item in value.split(",") if item.strip()]
    ...
```

`.env` 中可写：

```bash
ALLOWED_API_KEYS=["dev-local-key"]
# 或
CORS_ORIGINS=http://localhost:3000,http://localhost:8080
```

#### 1.4 生产环境校验

```python
@model_validator(mode="after")
def validate_production_settings(self) -> Self:
    if self.app_env == AppEnv.PRODUCTION:
        if self.debug:
            raise ValueError("debug must be False in production")
    return self
```

#### 1.5 `get_settings()` 缓存

```python
@lru_cache
def get_settings() -> Settings:
    return Settings()
```

- 进程内单例，避免重复解析 `.env`  
- 测试时可用 `get_settings.cache_clear()` 刷新  

---

### 第 2 节：异常体系（1.25h）

#### 2.1 分层异常设计

`src/core/exceptions.py` 定义平台统一异常树：

```text
AgentPlatformError (base)
├── AuthenticationError (401)
├── AuthorizationError (403)
├── NotFoundError (404)
├── ValidationError (422)
├── LLMError (502)
│   ├── LLMTimeoutError (504)
│   ├── LLMRateLimitError (429)
│   └── CircuitBreakerOpenError (503)
├── ToolError / ToolNotFoundError / ToolPermissionError
├── MemoryError / SessionNotFoundError
├── RAGError / DocumentNotFoundError
└── TaskError / TaskNotFoundError / TaskApprovalRequiredError
```

#### 2.2 `AgentPlatformError` 核心字段

```python
class AgentPlatformError(Exception):
    code: ErrorCode = ErrorCode.INTERNAL_ERROR
    status_code: int = 500

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code.value, "message": self.message, ...}
```

API 层捕获后转为 JSON：

```json
{
  "code": "LLM_CIRCUIT_OPEN",
  "message": "Circuit breaker open for provider: openai/gpt-4o-mini"
}
```

#### 2.3 ErrorCode 与可观测性

| ErrorCode | 典型场景 | 告警级别 |
|-----------|----------|----------|
| `LLM_RATE_LIMITED` | 429 限流 | Warning，可重试 |
| `LLM_CIRCUIT_OPEN` | 熔断打开 | Critical，需运维介入 |
| `TOOL_PERMISSION_DENIED` | 权限配置问题 | Info，审计 |

---

### 第 3 节：structlog 结构化日志（0.75h）

#### 3.1 为什么用 structlog

| 普通 logging | structlog |
|--------------|-----------|
| 字符串拼接 | 键值对结构化 |
| 难以机器解析 | JSON 一行一条，ELK/Loki 友好 |
| 敏感信息易泄露 | 内置 masking processor |

#### 3.2 `src/core/logging.py` 走读

处理器链：

```text
merge_contextvars → add_log_level → TimeStamper → StackInfoRenderer → _masking_processor → JSON/Console Renderer
```

```python
def setup_logging(*, log_level: str = "INFO", json_output: bool = False) -> None:
    StructlogLoggerFactory().configure(log_level=log_level, json_output=json_output)
```

- 开发环境：`json_output=False` → 彩色 ConsoleRenderer  
- 生产环境：`json_output=True` → JSONRenderer  

#### 3.3 脱敏处理器

```python
def _masking_processor(..., event_dict: dict) -> dict:
    masker = DefaultSensitiveDataMasker()
    return masker.mask(event_dict)
```

自动脱敏 API Key、JWT、手机号等（见 `src/core/masking.py`）。

#### 3.4 日志调用示例

```python
import structlog
logger = structlog.get_logger(__name__)

logger.info("agent.run.completed", run_id="run_abc", duration_ms=3420, tenant_id="t1")
```

输出（JSON 模式）：

```json
{"event": "agent.run.completed", "run_id": "run_abc", "duration_ms": 3420, "level": "info", "timestamp": "..."}
```

---

## 下午实战手册（4 小时）

### Step 1：阅读 config.py 全文（30 分钟）

```bash
cd $ROOT
less src/core/config.py
```

创建 `notes/day07-config-env-vars.md`，列出 **至少 15 个** 环境变量：

| 环境变量 | Settings 字段 | 默认值 | 说明 |
|----------|---------------|--------|------|
| `APP_ENV` | `app_env` | development | 部署环境 |
| `DATABASE_URL` | `database_url` | postgresql+asyncpg://... | 异步 PG 连接 |
| ... | | | |

对照 `.env.example`：

```bash
grep -E "^[A-Z]" .env.example | head -30
```

### Step 2：交互式加载 Settings（25 分钟）

```bash
source .venv/bin/activate
python -c "
from src.core.config import get_settings
s = get_settings()
print('app_env:', s.app_env)
print('llm_default_model:', s.llm_default_model)
print('allowed_api_keys:', s.allowed_api_keys)
print('is_development:', s.is_development)
"
```

修改 `.env` 中 `LOG_LEVEL=DEBUG`，再次运行确认生效（若字段被读取）。

### Step 3：配置日志并观察输出（35 分钟）

创建 `labs/day07_logging_demo.py`：

```python
"""Day 07: structlog 日志实验"""
from src.core.logging import setup_logging
import structlog

def main() -> None:
    setup_logging(log_level="DEBUG", json_output=False)
    log = structlog.get_logger("training.day07")
    log.info("demo.start", user_id="u123")
    log.warning("demo.retry", attempt=2, operation="llm.complete")
    log.debug("demo.detail", api_key="sk-secret1234567890")  # 观察是否脱敏

    setup_logging(log_level="INFO", json_output=True)
    log2 = structlog.get_logger("training.day07")
    log2.info("demo.json_mode", tenant_id="tenant_1")

if __name__ == "__main__":
    main()
```

```bash
python labs/day07_logging_demo.py
```

在笔记中记录：敏感字段 `api_key` 输出是否被 mask。

### Step 4：异常抛出与序列化（30 分钟）

创建 `labs/day07_exceptions_demo.py`：

```python
"""Day 07: 异常体系实验"""
from src.core.exceptions import (
    CircuitBreakerOpenError,
    LLMRateLimitError,
    ToolNotFoundError,
    AgentPlatformError,
)

def demo() -> None:
  errors: list[AgentPlatformError] = [
      LLMRateLimitError("rate limited by OpenAI"),
      CircuitBreakerOpenError("circuit open", details={"provider": "openai/gpt-4o-mini"}),
      ToolNotFoundError("tool 'search' not found"),
  ]
  for exc in errors:
      print(f"{exc.__class__.__name__}: code={exc.code.value}, status={exc.status_code}")
      print("  json:", exc.to_dict())

if __name__ == "__main__":
    demo()
```

```bash
python labs/day07_exceptions_demo.py
```

### Step 5：逐步走读 exceptions.py（40 分钟）

```bash
wc -l src/core/exceptions.py
rg "class \w+Error" src/core/exceptions.py
```

在 `notes/day07-exceptions-map.md` 绘制异常树（文本或 Mermaid），标注每个类的 `status_code`。

### Step 6：生产环境校验实验（20 分钟）

```bash
APP_ENV=production DEBUG=true python -c "
from src.core.config import Settings
try:
    Settings()
except Exception as e:
    print('expected error:', e)
"
```

理解 `validate_production_settings` 如何防止危险配置上线。

### Step 7：Core 层在 bootstrap 中的位置（30 分钟）

```bash
rg "setup_logging|get_settings" src/ -l
head -80 src/infrastructure/bootstrap.py 2>/dev/null || head -80 src/main.py
```

记录：应用启动时谁先加载 Settings、谁配置 logging。

### Step 8：运行 core 相关测试（20 分钟）

```bash
pytest tests/core/ -v --tb=short 2>/dev/null || pytest tests/ -q -k "config or exception or logging"
```

### Step 9：Git 提交（10 分钟）

```bash
git add labs/ notes/day07-*.md
git commit -m "training: Day07 配置日志异常 Core 层练习"
```

---

## 当日验收清单

- [ ] `notes/day07-config-env-vars.md` 含 15+ 环境变量说明  
- [ ] 能解释 `get_settings()` 与 `@lru_cache` 的作用  
- [ ] `labs/day07_logging_demo.py` 运行成功，理解 JSON vs Console 输出  
- [ ] 能说出 5 种 `LLMError` 子类及对应 HTTP 状态码  
- [ ] `AgentPlatformError.to_dict()` 输出格式正确  
- [ ] 理解列表类型环境变量两种写法（JSON / 逗号分隔）  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：修改 `.env` 后为何有时不生效？**  
A：`get_settings()` 有缓存；重启进程或 `get_settings.cache_clear()`。热重载 uvicorn 会重启 worker。

**Q：`ErrorCode` 与 HTTP status 为何分开？**  
A：同一 status（如 503）可能对应不同业务码（`LLM_CIRCUIT_OPEN` vs 服务不可用）；客户端用 `code` 精细处理。

**Q：structlog 与普通 logging 能共存吗？**  
A：能。本项目用 `structlog.stdlib.LoggerFactory` 桥接标准库。

---

## 作业与复盘（0.5h）

1. 通读 `.env.example` 全文，圈出 Day 8–10 会用到的变量（`DATABASE_URL`、`REDIS_URL`、`OPENAI_API_KEY`）  
2. 预习 `src/infrastructure/db/session.py` 如何消费 `Settings.database_url`  
3. 思考：若新增 `AZURE_OPENAI_ENDPOINT`，应加在 `Settings` 哪个配置块？  

---

**Day 07 完成标志**：掌握 Settings 注入模式、异常 JSON 化、structlog 基本用法，为 infrastructure 层连接外部系统打好基础。
