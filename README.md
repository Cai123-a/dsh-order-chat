![DSH Commerce · DeepSeek Harness](docs/cover.svg)

# DSH Commerce · AI 原生智能商城

[![CI](https://github.com/Cai123-a/dsh-order-chat/actions/workflows/ci.yml/badge.svg)](https://github.com/Cai123-a/dsh-order-chat/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Cai123-a/dsh-order-chat)](https://github.com/Cai123-a/dsh-order-chat/releases/latest)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)](backend/requirements.txt)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-0878cf)](compose.yaml)
[![License MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[English](README.en.md) · [动态演示](#动态演示) · [系统截图](#系统截图) · [快速开始](#快速开始) · [文档中心](#文档中心) · [更新记录](CHANGELOG.md)

用 **DeepSeek Harness、Python / FastAPI 和 React** 构建的开源单店商城。顾客可以在对话里挑选商品，核对草稿后自行提交订单。运营人员可以沿订单明细查到 SKU 和实时库存，再根据销量评估补货需求。

**无需 API Key 即可体验。** 默认用本地规则处理示例对话，使用 SQLite 保存数据。接入模型后可通过 MCP 调用工具，按需加载 Skills。

## 动态演示

输入「帮我下单 2 个无线鼠标」，查看订单草稿，使用优惠码，再到运营后台查看 SKU 的关联关系。

![本地演示模式下的选品、订单草稿、优惠结算与本体图谱](docs/demo.gif)

## 核心特性

| 场景 | 可以做什么 |
| --- | --- |
| AI 导购 | 按预算查价和库存，生成订单草稿，查询本人订单与物流 |
| 商城交易 | 管理商品规格、购物车、优惠券、结算、发货和按件退货 |
| 运营后台 | 分配员工角色，处理工单、核对收支，追踪库存和审计记录 |
| 经营分析 | 查看销售对比、补货、会员召回、交叉推荐、退货分析和降价模拟 |
| [Ontology 本体中心](docs/ontology.md) | 查看 12 类内置对象与 11 条关系，按对象查询，发布规则与模型版本 |
| [MCP 与 Skills](docs/ai.md) | 测试外部工具、导入 Markdown 指令，按使用范围启停扩展 |

## 系统截图

点击截图可查看原图。另见 [Skill 导入示例](docs/screenshots/skills.png)。

| 商城前台 · 商品与分类 | AI 导购 · 订单草稿 |
| --- | --- |
| [![商城前台 · 商品与分类](docs/screenshots/store.png)](docs/screenshots/store.png) | [![AI 导购 · 订单草稿](docs/screenshots/ai-guide.png)](docs/screenshots/ai-guide.png) |

| 经营看板 · 收支和待办 | 经营分析 · 补货建议 |
| --- | --- |
| [![经营看板 · 收支和待办](docs/screenshots/operations.png)](docs/screenshots/operations.png) | [![经营分析 · 补货建议](docs/screenshots/analytics.png)](docs/screenshots/analytics.png) |

| Ontology · SKU 关系 | MCP · 连接测试 |
| --- | --- |
| [![Ontology · SKU 关系](docs/screenshots/ontology.png)](docs/screenshots/ontology.png) | [![MCP · 连接测试](docs/screenshots/mcp.png)](docs/screenshots/mcp.png) |

## AI 技术架构

**DeepSeek Harness** 编排模型与工具调用，**MCP** 连接业务服务，**Skills** 描述工作步骤，**Ontology** 定义业务对象如何关联。以「上次买的鼠标还有货吗」为例，查询路径是 `订单 → 订单明细 → SKU → 库存`。

```mermaid
flowchart TD
    UI["商城与运营后台"] --> API["Python · FastAPI"]
    API --> Orders["交易与履约"]
    API --> DSH["DeepSeek Harness"]
    DSH <--> Model["DeepSeek"]
    Skills["Skills"] --> DSH
    DSH --> MCP["MCP"]
    MCP --> Tools["商品与订单工具"]
    Tools --> Orders
    MCP --> Graph["本体查询与经营分析"]
    API --> Graph
    MCP --> Ext["外部 MCP 服务"]
    Orders --> DB[("SQLite / PostgreSQL")]
    Graph --> DB
```

内置导购只能准备草稿，提交订单时由后端复核价格和库存。经营助手以只读方式查询报表。外部 MCP 的权限由接入服务控制。[查看架构设计](docs/architecture.md)

## 快速开始

安装 Git 和 Docker，使用 Compose 2.24 或更新版本。也可下载 [最新版本源码](https://github.com/Cai123-a/dsh-order-chat/releases/latest)，解压后在项目根目录执行最后一条命令。

```bash
git clone https://github.com/Cai123-a/dsh-order-chat.git
cd dsh-order-chat
docker compose up --build -d --wait
```

1. 打开本机 [AI 导购](http://127.0.0.1:5173/#chat)，发送「帮我下单 2 个无线鼠标」。
2. 点「去结算」，使用测试地址和优惠码 `WELCOME10`。初始商品合计 ¥178，优惠 ¥10，运费 ¥10，应付 ¥178。
3. 提交并模拟付款，在 [经营看板](http://127.0.0.1:5173/#admin/report) 查看待发货订单。[继续体验发货和售后](docs/commerce.md#跑通第一笔订单)

使用 `docker compose down` 停止服务并保留数据。也可以[在本地分别开发前后端](docs/development.md#本地开发)。

> [!IMPORTANT]
> 仅供可信本机开发与测试。默认未设置 `STORE_ADMIN_TOKEN` 时，未登录访客可进入演示后台。支付仅支持模拟与 Stripe 测试环境，物流需人工录单。[安全说明](SECURITY.md)

## 技术栈

前端采用 React、Vite 和 React Flow，后端使用 Python 3.11+、FastAPI 和 Pydantic。数据默认存入 SQLite，可切换 PostgreSQL。源码开发需要 Node.js 24.9+。

## 文档中心

| 想了解的内容 | 阅读入口 |
| --- | --- |
| 理解业务与数据 | [商城交易](docs/commerce.md) · [本体建模与报表](docs/ontology.md) |
| 修改代码与接入 AI | [系统架构](docs/architecture.md) · [本地开发](docs/development.md) · [DSH、MCP 与 Skills](docs/ai.md) |
| 部署与排错 | [配置、权限与迁移](docs/setup.md) · [常见问题](docs/faq.md) |

## 路线图与贡献

后续优先验证并发交易一致性、导购回归用例与分析结果可追溯性。详见 [路线图](ROADMAP.md)。

欢迎按[贡献指南](CONTRIBUTING.md)提交修改，或[报告问题与提出建议](https://github.com/Cai123-a/dsh-order-chat/issues/new/choose)。安全问题请遵循[私下报告流程](SECURITY.md)。

## 许可

[MIT License](LICENSE)
