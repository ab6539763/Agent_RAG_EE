# Day 27 — Console 前端 SPA（Phase 6）

> **阶段**：Phase 6 — 可视化 Console  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-26.md](./day-26.md)  
> **下一天**：[day-28.md](./day-28.md)

---

## 学习目标

学完本日后，你应能够：

1. 说明 FastAPI 如何将 `src/api/static/console/` 挂载为 `/console/` SPA  
2. 读懂 `index.html` 布局结构与 `app.js` 的模块划分（导航、状态、渲染、API 封装）  
3. 在浏览器中完成 Agent SSE 流式调试与 RAG 上传检索  
4. 解释开发环境「免登录」与生产环境 `X-API-Key` 的前端行为差异  
5. 对 Console 九模块各写一句「调用的后端 API」说明  

---

## 课前准备

- 已完成 Day 26：`/platform/*` 后端 API 可返回 JSON  
- API 已启动：`uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload`  
- `.env` 中 `APP_ENV=development`（Console 免 Key）  
- 浏览器：Chrome / Edge / Firefox 均可；建议打开 DevTools → Network  

---

## 上午课件（3.5 小时）

### 第 1 节：静态资源挂载与 SPA 架构（1.25h）

#### 1.1 为什么用「零构建」前端

本项目 Console 采用 **纯 HTML + CSS + 单文件 JS**，不引入 Vite/Webpack：

| 方案 | 优点 | 本项目选择 |
|------|------|-----------|
| React/Vue 构建链 | 组件化、生态丰富 | 运维 Console 功能固定，维护成本需控制 |
| 原生 SPA | 无 node 构建、改完刷新即生效 | ✅ 适合内网 DevOps 面板 |

Console 与 API **同源**（`localhost:8000`），`fetch` 无跨域问题。

#### 1.2 FastAPI 挂载点

在 `src/api/main.py` 中：

```python
console_dir = Path(__file__).resolve().parent / "static" / "console"
if console_dir.exists():
    app.mount("/console", StaticFiles(directory=str(console_dir), html=True), name="console")
```

要点：

- `html=True`：访问 `/console/` 自动返回 `index.html`  
- 静态文件路径：`src/api/static/console/{index.html, app.js, styles.css}`  
- 与 `/platform/*` JSON API 分离：前端是静态资源，数据走 REST  

#### 1.3 文件职责

| 文件 | 职责 |
|------|------|
| `index.html` | 页面骨架：侧边栏、顶栏、`#content` 主区域 |
| `styles.css` | 深色主题、卡片、表格、事件流样式 |
| `app.js` | 全部交互逻辑（约 470 行，按页面模块组织） |

```mermaid
flowchart LR
    Browser[浏览器 /console/] --> HTML[index.html]
    HTML --> JS[app.js]
    JS --> Platform["/platform/*"]
    JS --> API["/v1/*"]
    Platform --> SVC[PlatformConsoleService]
```

---

### 第 2 节：`index.html` 结构导读（0.75h）

#### 2.1 布局分区

```html
<div id="app" class="layout">
  <aside class="sidebar">   <!-- 品牌 + 导航 + 连接状态 -->
  <main class="main">       <!-- 顶栏标题 + #content 动态区 -->
</div>
<script src="app.js"></script>
```

- `#nav`：由 JS 根据 `NAV` 常量动态渲染  
- `#pageTitle`：当前模块标题  
- `#healthBadge` / `#versionBadge`：概览页加载后更新  
- `#connStatus`：开发模式显示「免登录」  

#### 2.2 无框架的状态管理

`app.js` 顶部：

```javascript
const state = {
  page: "overview",
  overview: null,
  endpoints: [],
};
```

- `state.page`：当前路由（字符串，非 URL hash）  
- 切换页面：`state.page = id` → `render()`  
- 无 Vuex/Redux：Console 规模下全局 `state` 足够  

---

### 第 3 节：`app.js` 模块划分（1.5h）

#### 3.1 导航常量 `NAV`

九模块与 Day 26 后端一一对应：

| id | 标签 | 主要 API |
|----|------|----------|
| `overview` | 概览 | `GET /platform/overview` |
| `agent` | Agent 调试 | `POST /v1/agents/run`（SSE） |
| `api` | API 探索 | `GET /platform/endpoints` |
| `tests` | 测试中心 | `POST /platform/tests/run` |
| `loadtest` | 压测中心 | `POST /platform/loadtest/run` |
| `rag` | RAG 管理 | `POST /v1/rag/documents`, `/v1/rag/search` |
| `tasks` | 任务管理 | `POST /v1/agents/tasks` |
| `metrics` | 指标监控 | `GET /platform/metrics/summary` |
| `settings` | 系统设置 | `GET /platform/settings` |

#### 3.2 核心工具函数

```javascript
const $ = (sel) => document.querySelector(sel);

async function api(path, opts = {}) {
  const res = await fetch(path, { ...opts, headers: { ...headers(), ...opts.headers } });
  // 解析 JSON，非 2xx 抛错
}

function esc(s) { /* HTML 转义，防 XSS */ }
function badge(status) { /* healthy / degraded / unhealthy 徽章 */ }
```

- `api()`：统一错误处理，页面 `try/catch` 显示 `alert-error`  
- `esc()`：用户输入与 API 返回写入 DOM 前必须转义  

#### 3.3 渲染调度 `render()`

```javascript
async function render() {
  renderNav();
  switch (state.page) {
    case "overview": await renderOverview(); break;
    case "agent": renderAgent(); break;
    // ... 其余模块
  }
}
```

每个 `renderXxx()` 负责：拼 HTML 字符串 → `content().innerHTML = ...` → 绑定事件。

#### 3.4 Agent 调试：SSE 客户端（重点）

`runAgentStream()` 流程：

1. `fetch("/v1/agents/run", { body: JSON.stringify({ stream: true, ... }) })`  
2. `res.body.getReader()` 读取字节流  
3. 按 `\n\n` 切分 SSE 事件块  
4. 解析 `event:` 与 `data:` 行 → `appendEvent()`  

与后端 `sse-starlette` 格式对齐；学完可对照 Day 18 SSE 课件。

#### 3.5 轮询模式：测试中心与压测中心

`pollTestRun(id)` / `pollLoadTest(id)`：

- 每 2 秒 `GET /platform/tests/{id}` 或 `/platform/loadtest/{id}`  
- 最多 120 次（约 4 分钟）  
- `status === "running"` 继续等待，否则展示结果并刷新历史表  

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录（以下 `$ROOT`）

### Step 1：启动全栈环境（20 分钟）

```bash
cd $ROOT
source .venv/bin/activate
docker compose -f deploy/docker-compose.yml up -d postgres redis
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

验证静态挂载：

```bash
curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/console/
# 期望 200

curl -s http://localhost:8000/console/app.js | head -3
```

### Step 2：浏览器走查九模块（45 分钟）

打开：**http://localhost:8000/console/**

按顺序操作并截图存档：

1. **概览** — 确认健康/就绪徽章、组件表有数据  
2. **Agent 调试** — 默认消息点「流式执行」，观察右侧事件流  
3. **API 探索** — 任选 `GET /health` 点「试用」  
4. **测试中心** — 先只看历史表（明天全量跑）  
5. **压测中心** — 浏览表单（Day 29 再跑）  
6. **RAG 管理** — 上传一个小 `.txt`，再检索  
7. **任务管理** — 提交一条异步任务（需 Worker 时另开终端）  
8. **指标监控** — 查看 counters 与 `/metrics` 链接  
9. **系统设置** — 确认密钥字段已脱敏  

### Step 3：DevTools 分析 Agent SSE（40 分钟）

1. 打开 Network，筛选 `run`  
2. 点击「流式执行」  
3. 查看 Response：应为 `text/event-stream` 或分块文本  
4. 在 Console 面板无红色报错  

若失败：检查 `OPENAI_API_KEY`；无 Key 时可用「同步执行」观察错误 JSON。

### Step 4：RAG 端到端（30 分钟）

创建测试文件：

```bash
echo "Agent Platform 支持 RAG 混合检索与 BM25 降级。" > /tmp/console-rag-demo.txt
```

在 Console **RAG 管理** 上传该文件 → 检索关键词 `BM25` → 记录返回 JSON。

### Step 5：阅读 `styles.css` 设计令牌（20 分钟）

打开 `src/api/static/console/styles.css`，理解：

- CSS 变量：`--bg`, `--accent`, `--danger`  
- `.card` / `.grid-3` / `.event-log` 布局  
- `.badge-ok` / `.badge-err` 与 `badge()` 函数对应  

### Step 6：小幅定制练习（45 分钟）

在 `app.js` 的 `NAV` 中为「概览」改图标或加 `title` 提示（仅前端）：

```javascript
{ id: "overview", icon: "📊", label: "概览 · 系统总览" },
```

刷新浏览器验证。可选：在 `renderOverview()` 底部加一行「最后刷新时间」。

```bash
git checkout -b cursor/training-day27-<你的名字>-7af5
git add src/api/static/console/app.js
git commit -m "training: Day27 Console 前端标签定制"
```

### Step 7：生产模式对比（可选，20 分钟）

临时改 `.env`：`APP_ENV=production`，重启 API，刷新 Console。

- 观察哪些 `fetch` 返回 401  
- 理解为何压测脚本与 K8s 需配置 `X-API-Key`  
- 测完改回 `development`  

---

## 当日验收清单

- [ ] `http://localhost:8000/console/` 200，九模块导航均可切换  
- [ ] Agent 流式调试能在事件流中看到 `run_started` / `token` / `run_completed` 类事件  
- [ ] RAG 页面上传文件并成功检索  
- [ ] 能画出 `index.html` → `app.js` → `/platform/*` 与 `/v1/*` 的数据流  
- [ ] 说出 `api()`、`render()`、`runAgentStream()` 各自职责  
- [ ] 学习笔记中列出九模块与后端 API 对照表  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：Console 空白页 / 404？**  
A：确认 `src/api/static/console/index.html` 存在；`uvicorn` 工作目录为项目根；访问 URL 带尾部斜杠 `/console/`。

**Q：概览一直转圈报错？**  
A：检查 `/platform/overview` 是否 200；Day 26 Platform 服务是否初始化。

**Q：SSE 事件流为空？**  
A：看 Network 中 `run` 请求状态码；503 可能是 LLM 熔断；检查 API 日志。

**Q：RAG 上传 401？**  
A：若 `APP_ENV=production`，需在 `fetch` 加 `X-API-Key`；开发环境应免登录。

**Q：改 `app.js` 不生效？**  
A：硬刷新 `Ctrl+Shift+R`；确认未改错路径；`--reload` 不监听静态文件时需手动刷新。

---

## 作业与复盘（0.5h）

1. 阅读 [开发手册 §6 可视化 Console 使用](../开发手册_中文版.md#6-可视化-console-使用)  
2. 在笔记中回答：为何 Console 用 `innerHTML` 拼模板而非 JSX？权衡是什么？  
3. 预习明天：`pytest` 全量命令与 `--cov-fail-under=80` 含义  

---

**Day 27 完成标志**：Console 九模块均可操作，Agent SSE 与 RAG 走通，理解 `index.html` + `app.js` 模块结构。
