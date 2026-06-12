# ADR-001: 分层架构与依赖规则

## 状态

已接受

## 背景

企业级 Agent 平台需要支持长期演进、多团队协作和可测试性。需要明确的模块边界和依赖方向。

## 决策

采用四层架构 + Core 横切层:

```
api → service → domain → infrastructure
                  ↓
                 core
```

- **domain 层** 只包含业务抽象（Protocol/ABC）和领域模型（Pydantic），不依赖任何基础设施
- **infrastructure 层** 实现 domain 定义的端口（Port），适配外部系统
- **service 层** 编排 domain 组件完成业务用例
- **api 层** 处理 HTTP 协议转换，不含业务逻辑

## 理由

1. domain 层可独立单元测试，无需启动 DB/Redis
2. 替换基础设施（如 pgvector → Milvus）只需新增 adapter
3. 依赖方向单一，避免循环依赖

## 后果

- 需要维护 interface + implementation 两套代码
- service 层作为编排层不可省略（避免 api 层膨胀）
- 新增外部依赖时必须先在 domain 定义 Protocol
