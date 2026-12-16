# 系统架构

[项目首页](../README.md) · [文档中心](../README.md#文档中心)

## 技术栈

| 层 | 技术 | 职责 |
| --- | --- | --- |
| 前端 | JavaScript / JSX、React、Vite | 商品、购物车、结算、订单、AI 导购与后台 |
| 后端 | **Python 3.11+、FastAPI、Uvicorn、Pydantic** | 接收请求、校验输入、处理订单并管理扩展 |
| AI 编排 | 官方 DeepSeek Harness Python SDK、Cordis、MCP Python SDK | 启动 DSH 运行时，加载 Skill，连接内置和外部工具 |
| 数据存储 | SQLite / PostgreSQL 17（psycopg 3） | 保存订单、金额快照及 MCP、Skill 的配置和启用状态 |

## 项目架构

```mermaid
flowchart LR
    Web["React 商城、AI 导购与运营后台"] -->|"浏览、结算、履约与管理"| Backend["Python / FastAPI"]
    Backend -->|"通过 Python SDK 启动并装配扩展"| Harness["DSH sdk-minimal"]
    Harness <-->|"模型请求与工具调用"| Model["DeepSeek 模型"]
    Harness -->|"MCP · stdio"| Tools["Python 订单工具"]
    Tools -->|"生成草稿、查询订单"| Orders["Python 订单业务模块"]
    Harness -->|"调用 MCP 工具、加载 Skill"| Extensions["MCP 服务和 Skill"]
    Backend -->|"购物车、结算、付款与履约"| Orders
    Backend -->|"读写扩展配置"| DB[("SQLite / PostgreSQL")]
    Backend --> Accounts["账号、权限与工单"]
    Accounts --> DB
    Worker["定时任务 · 超时释放与渠道核对"] --> DB
    Worker --> Stripe["Stripe 测试环境"]
    Stripe -->|"签名事件"| Backend
    Orders -->|"读写订单"| DB
```

## 对话编排

游客对话保存在浏览器，登录账号保留最近 50 轮对话，刷新时从服务端同步。每条消息附带最近十条历史。单个后端进程可并行处理四个会话，同一顾客同一时间处理一条消息。页面通过 NDJSON 展示运行进度和最终回复，停止等待后已启动的后台任务可能继续执行到完成或超时。FastAPI 校验输入和读取已启用的扩展配置。DSH 模式下，后端通过 Python SDK 为每轮启动一个 `sdk-minimal` 进程，等待该轮结束后关闭进程。DSH 负责调用模型、执行模型选中的工具，并将工具结果交回模型生成回复。

内置订单工具由 Python MCP 服务以 `OrderChat` 命名空间提供。订单助手可调用 `list_products` 查看商品与价格，调用 `create_order_draft` 生成草稿，以及通过 `get_order` 或 `list_orders` 查询已确认订单。工具进程和 FastAPI 共用订单业务模块与数据库。Cordis 挂载内置工具和已启用的扩展，默认的 Shell、文件和目录操作工具处于停用状态。

## 写入边界

| 入口 | 可以完成的任务 | 提交条件 |
| --- | --- | --- |
| 顾客导购 | 读取商品与本人订单、准备草稿 | 顾客在结算页确认，订单服务再次校验 |
| 经营助手 | 查询本体关联与经营报表 | 只读分析，实际变更由员工处理 |
| 本体动作 | 发货、调价、调库存 | 后端校验权限、模型版本及业务状态 |
| 外部 MCP | 由接入服务定义 | 后台限制使用范围，外部服务负责自身鉴权 |

## 运行方式

本地开发时由 Vite 代理前端请求。Docker 使用 [容器入口](../backend/container.py) 在同一个 FastAPI 应用中挂载前端构建产物。两种方式都调用相同的订单服务。选择运行方式时请留意 [数据目录与端口](setup.md#docker-compose)。

进一步阅读 [交易与库存](commerce.md) · [本体与报表](ontology.md) · [AI 扩展](ai.md)
