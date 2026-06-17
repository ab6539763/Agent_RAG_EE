# Agent Platform — 30 天详细课件与代码实战手册

> 本目录为 [培训课程总纲](../培训课程_30天_大模型开发小白.md) 的 **逐日展开版**。  
> 每一天包含：**上午课件**（知识点详解）+ **下午一步一步代码实现手册**（命令、文件、验收）。

## 如何使用

1. 按 **Day 01 → Day 30** 顺序学习，不要跳天（除非复习）。
2. 每天先读完「课件」，再按「实战手册」逐步操作。
3. 当天 **验收清单** 全部打勾后再进入下一天。
4. 实现细节以仓库最终代码为准；每日手册描述的是 **从零增量搭建** 的路径。
5. 卡住时对照 [开发手册_中文版.md](../开发手册_中文版.md) 与对应 Phase 分支。

## 课程目录

| 天 | 主题 | 项目阶段 | 文档 |
|----|------|----------|------|
| Day 01 | Python 环境与 Git | 准备 | [day-01.md](./day-01.md) |
| Day 02 | HTTP / REST / FastAPI 初识 | 准备 | [day-02.md](./day-02.md) |
| Day 03 | 架构设计与 ADR | Phase 1 | [day-03.md](./day-03.md) |
| Day 04 | 领域接口定义 | Phase 1 | [day-04.md](./day-04.md) |
| Day 05 | Phase 1 验收 | Phase 1 | [day-05.md](./day-05.md) |
| Day 06 | asyncio 异步编程 | Phase 2 | [day-06.md](./day-06.md) |
| Day 07 | 配置 / 日志 / 异常 | Phase 2 | [day-07.md](./day-07.md) |
| Day 08 | PostgreSQL + Redis | Phase 2 | [day-08.md](./day-08.md) |
| Day 09 | LiteLLM 多模型 | Phase 2 | [day-09.md](./day-09.md) |
| Day 10 | 重试与熔断 | Phase 2 | [day-10.md](./day-10.md) |
| Day 11 | 大模型应用入门 | Phase 3 | [day-11.md](./day-11.md) |
| Day 12 | LangGraph 基础 | Phase 3 | [day-12.md](./day-12.md) |
| Day 13 | ReAct Agent | Phase 3 | [day-13.md](./day-13.md) |
| Day 14 | Planner / Multi-Agent | Phase 3 | [day-14.md](./day-14.md) |
| Day 15 | 工具系统 | Phase 3 | [day-15.md](./day-15.md) |
| Day 16 | 记忆系统设计 | Phase 4 | [day-16.md](./day-16.md) |
| Day 17 | Redis 短期记忆 | Phase 4 | [day-17.md](./day-17.md) |
| Day 18 | pgvector 长期记忆 | Phase 4 | [day-18.md](./day-18.md) |
| Day 19 | RAG 入库 | Phase 4 | [day-19.md](./day-19.md) |
| Day 20 | 混合检索 | Phase 4 | [day-20.md](./day-20.md) |
| Day 21 | Service 层 | Phase 5 | [day-21.md](./day-21.md) |
| Day 22 | Agent REST API | Phase 5 | [day-22.md](./day-22.md) |
| Day 23 | SSE 与 ARQ | Phase 5 | [day-23.md](./day-23.md) |
| Day 24 | Docker Compose | Phase 5 | [day-24.md](./day-24.md) |
| Day 25 | Kubernetes | Phase 5 | [day-25.md](./day-25.md) |
| Day 26 | Platform 后端 | Phase 6 | [day-26.md](./day-26.md) |
| Day 27 | Console 前端 | Phase 6 | [day-27.md](./day-27.md) |
| Day 28 | 全量测试 | Phase 6 | [day-28.md](./day-28.md) |
| Day 29 | 压测与生产清单 | Phase 6 | [day-29.md](./day-29.md) |
| Day 30 | 结业部署答辩 | 结业 | [day-30.md](./day-30.md) |

## 每日文档结构

每份 `day-XX.md` 均包含：

1. **元信息** — 学时、阶段、前置依赖  
2. **学习目标**  
3. **上午课件** — 分节理论（含图示与术语表）  
4. **下午实战手册** — 逐步编号（Step 1, 2, 3…）含完整命令与代码  
5. **当日验收清单**  
6. **常见问题**  
7. **作业与复盘**

## 分支对照

| 完成日 | 建议对照分支 |
|--------|-------------|
| Day 05 | `cursor/phase1-architecture-interfaces-7af5` |
| Day 10 | `cursor/phase2-core-infrastructure-llm-7af5` |
| Day 15 | `cursor/phase3-agents-tools-7af5` |
| Day 20 | `cursor/phase4-memory-rag-7af5` |
| Day 25 | `cursor/phase5-api-sse-deploy-7af5` |
| Day 27 | `cursor/platform-console-7af5` |
| Day 30 | `cursor/dev-manual-zh-7af5` |
