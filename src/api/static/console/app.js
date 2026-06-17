/** Agent Platform Console — SPA */

const NAV = [
  { id: "overview", icon: "📊", label: "概览" },
  { id: "agent", icon: "🤖", label: "Agent 调试" },
  { id: "api", icon: "🔌", label: "API 探索" },
  { id: "tests", icon: "🧪", label: "测试中心" },
  { id: "loadtest", icon: "⚡", label: "压测中心" },
  { id: "rag", icon: "📚", label: "RAG 管理" },
  { id: "tasks", icon: "📋", label: "任务管理" },
  { id: "metrics", icon: "📈", label: "指标监控" },
  { id: "settings", icon: "⚙️", label: "系统设置" },
];

const state = {
  page: "overview",
  apiKey: localStorage.getItem("ap_api_key") || "",
  overview: null,
  endpoints: [],
};

const $ = (sel) => document.querySelector(sel);
const content = () => $("#content");

function headers() {
  const h = { "Content-Type": "application/json" };
  if (state.apiKey) h["X-API-Key"] = state.apiKey;
  return h;
}

async function api(path, opts = {}) {
  const res = await fetch(path, { ...opts, headers: { ...headers(), ...opts.headers } });
  const text = await res.text();
  let data;
  try { data = JSON.parse(text); } catch { data = text; }
  if (!res.ok) throw new Error(data?.message || data?.detail || text || res.statusText);
  return data;
}

function badge(status) {
  const s = (status || "").toLowerCase();
  if (s === "healthy") return '<span class="badge badge-ok">healthy</span>';
  if (s === "degraded") return '<span class="badge badge-warn">degraded</span>';
  if (s === "unhealthy") return '<span class="badge badge-err">unhealthy</span>';
  return `<span class="badge badge-muted">${status || "—"}</span>`;
}

function renderNav() {
  $("#nav").innerHTML = NAV.map((n) =>
    `<button class="nav-item ${state.page === n.id ? "active" : ""}" data-page="${n.id}">
      <span>${n.icon}</span><span>${n.label}</span>
    </button>`,
  ).join("");
  document.querySelectorAll(".nav-item").forEach((el) => {
    el.onclick = () => { state.page = el.dataset.page; render(); };
  });
}

async function render() {
  renderNav();
  const item = NAV.find((n) => n.id === state.page);
  $("#pageTitle").textContent = item?.label || "Console";

  try {
    switch (state.page) {
      case "overview": await renderOverview(); break;
      case "agent": renderAgent(); break;
      case "api": await renderApiExplorer(); break;
      case "tests": await renderTests(); break;
      case "loadtest": await renderLoadTest(); break;
      case "rag": renderRag(); break;
      case "tasks": renderTasks(); break;
      case "metrics": await renderMetrics(); break;
      case "settings": await renderSettings(); break;
    }
  } catch (err) {
    content().innerHTML = `<div class="alert alert-error">${esc(err.message)}</div>
      <p class="sub">请确认 API Key 具有 admin 权限并已保存。</p>`;
  }
}

function esc(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

async function renderOverview() {
  const data = await api("/platform/overview");
  state.overview = data;
  $("#healthBadge").innerHTML = badge(data.health_status);
  $("#versionBadge").textContent = `v${data.version}`;

  content().innerHTML = `
    <div class="grid grid-3">
      <div class="card"><h3>健康状态</h3><div class="value">${badge(data.health_status)}</div><div class="sub">Liveness</div></div>
      <div class="card"><h3>就绪状态</h3><div class="value">${badge(data.ready_status)}</div><div class="sub">Readiness</div></div>
      <div class="card"><h3>环境</h3><div class="value" style="font-size:1.2rem">${esc(data.app_env)}</div><div class="sub">API ${esc(data.api_prefix)}</div></div>
    </div>
    <div class="card" style="margin-top:1rem">
      <h3>组件状态</h3>
      <div class="table-wrap"><table>
        <thead><tr><th>组件</th><th>状态</th><th>延迟</th><th>信息</th></tr></thead>
        <tbody>${(data.components || []).map((c) =>
          `<tr><td>${esc(c.name)}</td><td>${badge(c.status)}</td>
          <td>${c.latency_ms != null ? c.latency_ms.toFixed(1) + "ms" : "—"}</td>
          <td>${esc(c.message || "—")}</td></tr>`).join("") || "<tr><td colspan=4>无组件数据</td></tr>"}
        </tbody>
      </table></div>
    </div>
    <div class="grid grid-2" style="margin-top:1rem">
      ${(data.allowed_features || []).map((f) =>
        `<div class="card"><h3>${esc(f)}</h3><div class="sub">已启用</div></div>`).join("")}
    </div>`;
}

function renderAgent() {
  content().innerHTML = `
    <div class="split">
      <div class="card">
        <h3>Agent 执行 (SSE)</h3>
        <div class="form-group" style="margin-top:1rem">
          <label>消息</label>
          <textarea id="agentMsg" class="textarea">Hello, what is 2+2?</textarea>
        </div>
        <div class="form-row">
          <div class="form-group"><label>Agent 类型</label>
            <select id="agentType" class="select">
              <option value="react">react</option>
              <option value="planner_executor">planner_executor</option>
              <option value="multi_agent">multi_agent</option>
            </select>
          </div>
          <div class="form-group"><label>Session ID</label>
            <input id="sessionId" class="input" placeholder="自动生成" />
          </div>
        </div>
        <button id="runAgent" class="btn btn-primary">▶ 流式执行</button>
        <button id="runAgentSync" class="btn btn-ghost" style="margin-left:0.5rem">同步执行</button>
      </div>
      <div class="card">
        <h3>事件流</h3>
        <div id="eventLog" class="event-log" style="margin-top:1rem;max-height:420px;overflow:auto"></div>
      </div>
    </div>`;

  $("#runAgent").onclick = () => runAgentStream();
  $("#runAgentSync").onclick = () => runAgentSync();
}

async function runAgentStream() {
  const log = $("#eventLog");
  log.innerHTML = "";
  const body = {
    message: $("#agentMsg").value,
    agent_type: $("#agentType").value,
    stream: true,
  };
  const sid = $("#sessionId").value.trim();
  if (sid) body.session_id = sid;

  const res = await fetch("/v1/agents/run", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify(body),
  });
  if (!res.ok) { log.innerHTML = `<div class="alert alert-error">${await res.text()}</div>`; return; }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop();
    for (const part of parts) {
      const lines = part.split("\n");
      let event = "message", data = "";
      for (const line of lines) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        if (line.startsWith("data:")) data = line.slice(5).trim();
      }
      if (data) appendEvent(log, event, data);
    }
  }
}

function appendEvent(log, event, data) {
  const cls = event.includes("tool") ? "tool" : event.includes("error") ? "error" : event.includes("completed") ? "done" : "";
  const div = document.createElement("div");
  div.className = `event ${cls}`;
  div.textContent = `[${event}] ${data.slice(0, 300)}`;
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
}

async function runAgentSync() {
  const log = $("#eventLog");
  log.innerHTML = "<div class='alert alert-info'>执行中...</div>";
  const body = {
    message: $("#agentMsg").value,
    agent_type: $("#agentType").value,
    stream: false,
  };
  try {
    const data = await api("/v1/agents/run", { method: "POST", body: JSON.stringify(body) });
    log.innerHTML = `<div class="log">${esc(JSON.stringify(data, null, 2))}</div>`;
  } catch (e) {
    log.innerHTML = `<div class="alert alert-error">${esc(e.message)}</div>`;
  }
}

async function renderApiExplorer() {
  const endpoints = await api("/platform/endpoints");
  state.endpoints = endpoints;
  content().innerHTML = `
    <div class="card">
      <h3>API 端点 (${endpoints.length})</h3>
      <div class="table-wrap"><table>
        <thead><tr><th>方法</th><th>路径</th><th>说明</th><th>操作</th></tr></thead>
        <tbody>${endpoints.map((e, i) =>
          `<tr><td><span class="badge badge-muted">${esc(e.method)}</span></td>
          <td><code>${esc(e.path)}</code></td><td>${esc(e.summary || "—")}</td>
          <td><button class="btn btn-ghost btn-sm" onclick="tryEndpoint(${i})">试用</button></td></tr>`).join("")}
        </tbody>
      </table></div>
    </div>
    <div class="card" style="margin-top:1rem">
      <h3>响应</h3>
      <pre id="apiResponse" class="log">选择端点并点击「试用」</pre>
    </div>`;
}

window.tryEndpoint = async function (idx) {
  const e = state.endpoints[idx];
  const pre = $("#apiResponse");
  pre.textContent = "请求中...";
  try {
    const opts = { method: e.method, headers: headers() };
    if (e.method === "POST") {
      opts.body = JSON.stringify({ query: "test", top_k: 3 });
    }
    const res = await fetch(e.path, opts);
    const text = await res.text();
    pre.textContent = `HTTP ${res.status}\n${text}`;
  } catch (err) {
    pre.textContent = err.message;
  }
};

async function renderTests() {
  const runs = await api("/platform/tests");
  content().innerHTML = `
    <div class="card">
      <h3>运行单元测试</h3>
      <div class="form-row">
        <div class="form-group"><label>测试路径</label><input id="testPaths" class="input" value="tests" /></div>
        <div class="form-group"><label>Markers (可选)</label><input id="testMarkers" class="input" placeholder="e.g. not slow" /></div>
      </div>
      <button id="runTests" class="btn btn-primary">▶ 运行 Pytest</button>
      <div id="testStatus" style="margin-top:1rem"></div>
    </div>
    <div class="card" style="margin-top:1rem">
      <h3>历史记录</h3>
      <div class="table-wrap"><table>
        <thead><tr><th>ID</th><th>状态</th><th>通过/失败</th><th>覆盖率</th><th>耗时</th></tr></thead>
        <tbody>${runs.map((r) =>
          `<tr><td><code>${r.id.slice(0,8)}</code></td><td>${badge(r.status)}</td>
          <td>${r.passed}/${r.failed}</td><td>${r.coverage_percent != null ? r.coverage_percent + "%" : "—"}</td>
          <td>${r.duration_seconds}s</td></tr>`).join("") || "<tr><td colspan=5>暂无记录</td></tr>"}
        </tbody>
      </table></div>
      <pre id="testOutput" class="log" style="margin-top:1rem;display:none"></pre>
    </div>`;

  $("#runTests").onclick = async () => {
    const status = $("#testStatus");
    status.innerHTML = '<div class="alert alert-info">测试运行中...</div>';
    const body = {
      paths: $("#testPaths").value.split(",").map((s) => s.trim()).filter(Boolean),
      markers: $("#testMarkers").value || null,
      coverage: true,
    };
    const run = await api("/platform/tests/run", { method: "POST", body: JSON.stringify(body) });
    pollTestRun(run.id);
  };
}

async function pollTestRun(id) {
  const status = $("#testStatus");
  const out = $("#testOutput");
  for (let i = 0; i < 120; i++) {
    const run = await api(`/platform/tests/${id}`);
    if (run.status === "running") {
      status.innerHTML = `<div class="alert alert-info">运行中... (${i * 2}s)</div>`;
      await sleep(2000);
      continue;
    }
    const ok = run.status === "completed";
    status.innerHTML = `<div class="alert ${ok ? "alert-info" : "alert-error"}">
      ${ok ? "✅" : "❌"} ${run.passed} passed, ${run.failed} failed, 覆盖率 ${run.coverage_percent ?? "—"}%
    </div>`;
    out.style.display = "block";
    out.textContent = run.output || "";
    await renderTests();
    return;
  }
}

async function renderLoadTest() {
  const runs = await api("/platform/loadtest");
  content().innerHTML = `
    <div class="card">
      <h3>HTTP 压测</h3>
      <div class="form-row">
        <div class="form-group"><label>并发数</label><input id="ltConcurrency" type="number" class="input" value="50" /></div>
        <div class="form-group"><label>请求数</label><input id="ltRequests" type="number" class="input" value="2000" /></div>
        <div class="form-group"><label>Base URL (可选)</label><input id="ltBaseUrl" class="input" placeholder="http://127.0.0.1:8000" /></div>
      </div>
      <button id="runLt" class="btn btn-primary">⚡ 开始压测</button>
      <div id="ltStatus" style="margin-top:1rem"></div>
    </div>
    <div class="card" style="margin-top:1rem">
      <h3>压测历史</h3>
      <div id="ltHistory">${renderLoadHistory(runs)}</div>
    </div>`;

  $("#runLt").onclick = async () => {
    $("#ltStatus").innerHTML = '<div class="alert alert-info">压测运行中...</div>';
    const body = {
      concurrency: parseInt($("#ltConcurrency").value, 10),
      requests: parseInt($("#ltRequests").value, 10),
    };
    const url = $("#ltBaseUrl").value.trim();
    if (url) body.base_url = url;
    const run = await api("/platform/loadtest/run", { method: "POST", body: JSON.stringify(body) });
    pollLoadTest(run.id);
  };
}

function renderLoadHistory(runs) {
  if (!runs.length) return "<p class='sub'>暂无记录</p>";
  return runs.map((r) => {
    const rep = r.report || {};
  const eps = rep.endpoints || [];
    return `<div class="card" style="margin-bottom:0.75rem">
      <div style="display:flex;justify-content:space-between">
        <span><code>${r.id.slice(0,8)}</code> ${badge(r.status)}</span>
        <span class="sub">${rep.requests_per_second ? rep.requests_per_second + " RPS" : ""}</span>
      </div>
      ${eps.length ? `<div class="table-wrap"><table>
        <thead><tr><th>端点</th><th>成功率</th><th>平均延迟</th><th>P95</th></tr></thead>
        <tbody>${eps.map((e) => {
          const lat = e.latency_ms || {};
          return `<tr><td>${esc(e.name)}</td><td>${(e.success_rate * 100).toFixed(1)}%</td>
          <td>${lat.avg || e.latency_avg_ms || "—"}ms</td><td>${lat.p95 || e.latency_p95_ms || "—"}ms</td></tr>`;
        }).join("")}</tbody></table></div>` : ""}
    </div>`;
  }).join("");
}

async function pollLoadTest(id) {
  const status = $("#ltStatus");
  for (let i = 0; i < 120; i++) {
    const run = await api(`/platform/loadtest/${id}`);
    if (run.status === "running") {
      status.innerHTML = `<div class="alert alert-info">压测中... (${i * 2}s)</div>`;
      await sleep(2000);
      continue;
    }
    const rep = run.report || {};
    const ok = rep.passed !== false;
    status.innerHTML = `<div class="alert ${ok ? "alert-info" : "alert-error"}">
      ${ok ? "✅" : "❌"} 总请求 ${rep.total_requests || "—"}, RPS ${rep.requests_per_second || "—"},
      失败 ${rep.total_failures ?? "—"}
    </div>`;
    await renderLoadTest();
    return;
  }
}

function renderRag() {
  content().innerHTML = `
    <div class="split">
      <div class="card">
        <h3>文档上传</h3>
        <input type="file" id="ragFile" class="input" style="margin-top:1rem" />
        <button id="uploadRag" class="btn btn-primary" style="margin-top:0.75rem">上传</button>
        <div id="uploadResult" style="margin-top:1rem"></div>
      </div>
      <div class="card">
        <h3>检索测试</h3>
        <input id="ragQuery" class="input" value="test query" style="margin-top:1rem" />
        <button id="searchRag" class="btn btn-primary" style="margin-top:0.75rem">搜索</button>
        <pre id="searchResult" class="log" style="margin-top:1rem"></pre>
      </div>
    </div>`;

  $("#uploadRag").onclick = async () => {
    const file = $("#ragFile").files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/v1/rag/documents", { method: "POST", headers: { "X-API-Key": state.apiKey }, body: fd });
    const data = await res.json();
    $("#uploadResult").innerHTML = res.ok
      ? `<div class="alert alert-info">上传成功: ${esc(data.filename)}</div>`
      : `<div class="alert alert-error">${esc(data.message || JSON.stringify(data))}</div>`;
  };

  $("#searchRag").onclick = async () => {
    try {
      const data = await api("/v1/rag/search", {
        method: "POST",
        body: JSON.stringify({ query: $("#ragQuery").value, top_k: 5 }),
      });
      $("#searchResult").textContent = JSON.stringify(data, null, 2);
    } catch (e) {
      $("#searchResult").textContent = e.message;
    }
  };
}

function renderTasks() {
  content().innerHTML = `
    <div class="card">
      <h3>提交异步任务</h3>
      <textarea id="taskMsg" class="textarea" style="margin-top:1rem">Run a background agent task</textarea>
      <button id="submitTask" class="btn btn-primary" style="margin-top:0.75rem">提交任务</button>
      <pre id="taskResult" class="log" style="margin-top:1rem"></pre>
    </div>`;

  $("#submitTask").onclick = async () => {
    try {
      const data = await api("/v1/agents/tasks", {
        method: "POST",
        body: JSON.stringify({ message: $("#taskMsg").value }),
      });
      $("#taskResult").textContent = JSON.stringify(data, null, 2);
    } catch (e) {
      $("#taskResult").textContent = e.message;
    }
  };
}

async function renderMetrics() {
  const data = await api("/platform/metrics/summary");
  const counters = Object.entries(data.counters || {});
  content().innerHTML = `
    <div class="grid grid-2">
      ${counters.slice(0, 8).map(([k, v]) =>
        `<div class="card"><h3>${esc(k)}</h3><div class="value" style="font-size:1.2rem">${v}</div></div>`).join("") || '<div class="card"><p class="sub">暂无指标数据</p></div>'}
    </div>
    <div class="card" style="margin-top:1rem">
      <h3>Prometheus 原始采样</h3>
      <pre class="log">${esc(data.raw_sample || "")}</pre>
    </div>
    <button class="btn btn-ghost" style="margin-top:1rem" onclick="window.open('/metrics','_blank')">打开 /metrics</button>`;
}

async function renderSettings() {
  const data = await api("/platform/settings");
  content().innerHTML = `
    <div class="card">
      <h3>系统配置 (脱敏)</h3>
      <div class="table-wrap"><table>
        <tbody>
          ${Object.entries(data).map(([k, v]) =>
            `<tr><td>${esc(k)}</td><td><code>${esc(String(v))}</code></td></tr>`).join("")}
        </tbody>
      </table></div>
    </div>`;
}

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

$("#apiKey").value = state.apiKey;
$("#saveKey").onclick = () => {
  state.apiKey = $("#apiKey").value.trim();
  localStorage.setItem("ap_api_key", state.apiKey);
  render();
};

render();
