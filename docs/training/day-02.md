# Day 02 — HTTP、REST 与 FastAPI 初识

> **阶段**：准备  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-01.md](./day-01.md)  
> **下一天**：[day-03.md](./day-03.md)

---

## 学习目标

1. 理解 HTTP 请求/响应、状态码、JSON  
2. 读懂 FastAPI 路由与 OpenAPI 文档  
3. 能启动项目并访问 `/health`、`/docs`  
4. 理解 `api → service → domain` 分层  

---

## 课前准备

- Day 01 验收清单已完成  
- API 能启动：`uvicorn src.main:app --reload`  

---

## 上午课件（3.5h）

### 第 1 节：HTTP 与 REST（1.5h）

| 概念 | 说明 |
|------|------|
| 方法 | GET 查询、POST 创建/执行、DELETE 删除 |
| 状态码 | 200 成功、401 未认证、422 参数错误、503 不可用 |
| JSON | API 数据交换格式 |
| REST | 用 URL 表示资源，用方法表示动作 |

**Agent Platform 资源示例**：

| 方法 | 路径 | 资源 |
|------|------|------|
| GET | `/health` | 存活状态 |
| GET | `/ready` | 就绪（含 DB/Redis） |
| POST | `/v1/agents/run` | 执行 Agent |
| POST | `/v1/rag/documents` | 上传文档 |

### 第 2 节：FastAPI 核心（1.25h）

- `FastAPI()` 应用实例  
- `@router.get` / `@router.post` 装饰器  
- `APIRouter` 模块化路由  
- **依赖注入** `Depends()`：在路由函数参数中声明依赖  
- 自动生成 OpenAPI → `/docs`  

**工厂模式**：`create_app()` 统一注册路由、中间件、生命周期。

### 第 3 节：ADR-001 分层架构（0.75h）

阅读 [ADR-001](../adr/001-layered-architecture.md)：

```text
api → service → domain → (interfaces) ← infrastructure
```

- **domain**（agents/tools/memory/rag/llm）只依赖 `core` 接口  
- **infrastructure** 实现 DB/Redis，在启动时注入  
- 禁止：domain 依赖 FastAPI  

---

## 下午实战手册（4h）

### Step 1：阅读健康检查路由（30min）

打开 `src/api/routes/health.py`，找到：

- `GET /health` — 存活  
- `GET /ready` — 就绪，失败返回 503  
- `GET /metrics` — Prometheus  

### Step 2：curl 实验（45min）

```bash
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

```bash
curl -i http://localhost:8000/health
curl -i http://localhost:8000/ready
curl -s http://localhost:8000/ready | python -m json.tool
```

停止 Postgres 再请求 `/ready`，观察 503（理解就绪探针）。

### Step 3：阅读 create_app（45min）

打开 `src/api/main.py`，按顺序标注：

1. `lifespan` — 启动/关闭 container  
2. CORS 中间件  
3. `register_exception_handlers`  
4. `include_router` 顺序  
5. `/console` 静态挂载  

### Step 4：手写最小 FastAPI（60min）

在 `notes/day02_lab/` 创建练习（**不要提交到 src/**）：

```python
# notes/day02_lab/hello_app.py
from fastapi import FastAPI

app = FastAPI()

@app.get("/hello")
def hello(name: str = "world"):
    return {"message": f"Hello, {name}!"}
```

```bash
mkdir -p notes/day02_lab
cd notes/day02_lab
uvicorn hello_app:app --port 8001 --reload
curl "http://localhost:8001/hello?name=Agent"
```

对比练习 app 与项目 `create_app()` 的差异。

### Step 5：OpenAPI 探索（30min）

浏览器打开 http://localhost:8000/docs ，找到：

- `/v1/agents/run`  
- `/v1/rag/search`  

记录每个接口的 Request Body 字段名。

### Step 6：画请求路径图（30min）

在 `notes/day02.md` 中完善 Day01 空白图：

```text
curl → FastAPI(health.router) → PlatformHealthChecker → DB/Redis ping
```

---

## 当日验收清单

- [ ] 能解释 200 / 401 / 503 在本项目中的含义  
- [ ] 成功访问 `/health`、`/ready`、`/docs`  
- [ ] 能指出 `create_app()` 中 5 个配置步骤  
- [ ] 独立完成最小 `/hello` 练习  
- [ ] 笔记中有一张完整分层架构图  

## 常见问题

**Q：`/ready` 一直 503？**  
A：检查 `docker compose` 中 postgres/redis 是否 healthy，`DATABASE_URL` 是否正确。

**Q：开发环境需要 API Key 吗？**  
A：`APP_ENV=development` 时 Console 与大部分路由免 Key；生产需 `X-API-Key`。

---

## 作业与复盘（0.5h）

1. 更新 `notes/day02.md` 学习笔记  
2. 对照当日验收清单逐项打勾  
3. 预习 [day-03.md](./day-03.md) 的 ADR 阅读任务  

---

**Day 02 完成标志**：验收清单全部通过。
