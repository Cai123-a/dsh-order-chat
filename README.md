![DSH AI Store · DeepSeek Harness](docs/cover.svg)

# DSH AI 桌面商城

[English](README.en.md) · [快速开始](#快速开始) · [系统截图](#系统截图) · [本体中心](#ontology-本体中心) · [项目架构](#项目架构) · [贡献指南](CONTRIBUTING.md) · [路线图](ROADMAP.md)

[![CI](https://github.com/Cai123-a/dsh-order-chat/actions/workflows/ci.yml/badge.svg)](https://github.com/Cai123-a/dsh-order-chat/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Cai123-a/dsh-order-chat)](https://github.com/Cai123-a/dsh-order-chat/releases/latest)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)](backend/requirements.txt)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-0878cf)](compose.yaml)
[![License MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

用 **Python / FastAPI** 和 **React / Vite** 实现的单店商城，展示如何把 **DeepSeek Harness（DSH）** 接入真实的订单流程。顾客可以在对话中选品、生成草稿，核对金额后自己提交订单。运营人员可以沿着订单明细查到具体规格和库存，再处理发货、退货和补货。

**无需 API Key 即可体验。** 默认使用 SQLite、本地规则导购和模拟支付。接入模型后，DSH 通过 MCP 调用工具，按需加载 Skill。两种模式共用订单和库存数据。

> [!IMPORTANT]
> 仅供本地开发与测试。默认未设置 `STORE_ADMIN_TOKEN` 时，未登录访客可直接进入演示后台。请使用虚构收货信息，避免将开发服务暴露到公网。支付支持本地模拟和 Stripe 测试环境。

## 快速开始

### Docker Compose

下载并解压 [最新版本](https://github.com/Cai123-a/dsh-order-chat/releases/latest) 的源码，或克隆本仓库。启动 Docker，在仓库根目录执行以下命令。需要 Compose 2.24 及以上版本，无需在宿主机安装 Python 和 Node.js。

```bash
docker compose up --build -d --wait
```

打开 [AI 导购](http://127.0.0.1:5173/#chat)，直接[跑通第一笔订单](#跑通第一笔订单)。用 `docker compose down` 停止服务并保留数据。[端口、数据卷和故障排查](docs/setup.md#docker-compose)

### 本地开发

后端使用 **Python 3.11+**，推荐 Python 3.12。前端使用 **Node.js 24 LTS（24.9 或更新版本）** 和 npm。

先克隆仓库，进入项目根目录。已有代码可跳过这一步。

```bash
git clone https://github.com/Cai123-a/dsh-order-chat.git
cd dsh-order-chat
```

**Windows PowerShell** 创建并激活虚拟环境

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux** 创建并激活虚拟环境

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**安装依赖并启动**，以下命令适用于两种环境。

```bash
python -m pip install -r backend/requirements.txt
npm ci
npm run dev
```

打开 [http://127.0.0.1:5173](http://127.0.0.1:5173)。Vite 会把请求代理到本机 Python 服务。首次启动会自动建表。只启动后端时，激活虚拟环境后运行 `python -m backend`，服务默认监听 `127.0.0.1:3030`。

如果端口已被占用或被 Windows 保留，可在 `.env` 设置 `WEB_PORT=3175` 后重启，使用新端口访问页面。

### 跑通第一笔订单

![动态演示，按预算选品、生成订单草稿、使用优惠券并查看 SKU 关系](docs/demo.gif)

在同一浏览器里使用初始商品数据，保持游客状态即可完成下面的流程。

| 步骤 | 操作 | 可以核对的结果 |
| --- | --- | --- |
| 选品 | 在 [AI 导购](http://127.0.0.1:5173/#chat) 输入「预算 100 元，有什么商品」 | 导购列出单价 ¥89 的无线鼠标 `MS-01` |
| 生成草稿 | 输入「帮我下单 2 个无线鼠标」 | 草稿中有两件商品，此时尚未扣减库存 |
| 提交订单 | 点「去结算」，填写测试地址，应用 `WELCOME10` 并提交 | 商品 ¥178 − 优惠 ¥10 + 运费 ¥10，待付款金额 ¥178 |
| 履约 | 在「我的订单」模拟付款，再到「运营后台 → 商城运营 → 订单履约」录入承运商和运单号 | 返回导购输入完整订单号，可查到物流信息 |
| 售后 | 确认收货后申请退回一件，在后台审核，提交退货运单后验收为可售 | 「库存流水」显示下单扣减 2 件，退货回补 1 件 |

想看数据如何关联，可以复制订单号，到 [本体中心](http://127.0.0.1:5173/#admin/ontology) 按下文的步骤查询。想测试取消回补，可另建一笔待付款订单并取消。

### 按需配置

- [接入 DeepSeek Harness](docs/ai.md#接入-deepseek-harness) · [安装 MCP](docs/ai.md#安装-mcp) · [导入 Skill](docs/ai.md#导入-skill)
- [员工权限](docs/setup.md#运营与权限) · [迁移 PostgreSQL](docs/setup.md#数据库升级) · [Stripe 测试支付](docs/setup.md#支付演练)

## 系统截图

### AI 导购与订单草稿

在本地演示模式下，顾客先按单价筛选键盘和鼠标，再让导购生成订单草稿。核对商品、数量和合计金额后，点击「去结算」填写收货信息。

![AI 导购展示键盘和鼠标的单价与库存，并生成合计 388 元的待确认订单草稿](docs/screenshots/ai-guide.png)

### Ontology 关系图谱

在「运营后台 → 技术配置 → Ontology 本体」选中商品规格（SKU），可以看到订单明细如何关联商品和库存。右侧面板列出对应的数据源和关联字段。

![本体中心展示 12 个业务对象和 11 条关系，选中的 SKU 节点连接订单明细、商品和库存](docs/screenshots/ontology.png)

## 商城业务

| 入口 | 主要任务 |
| --- | --- |
| 商城与账号 | 搜索、分类筛选、按价格排序、加购、保存地址、结算、查物流、确认收货、评价和提交工单 |
| AI 导购 | 按预算查询商品、生成草稿、查询本人订单与售后进度 |
| 后台 · 商城运营 | 管理商品和库存、核对收支、发货、审核售后、处理工单、发放优惠券和经营分析 |
| 后台 · 技术配置 | 编辑 Ontology 对象与关系、发布规则、测试 MCP 服务、管理 Skill 和扩展使用范围 |
| 后台 · 系统管理 | 分配员工角色、查看操作记录 |

首次启动会导入四件示例商品。默认运费 ¥10，商品小计满 ¥299 免运费。优惠码 `WELCOME10` 在商品小计满 ¥100 时减 ¥10。注册或登录会合并当前浏览器游客的购物车与订单，登录会话有效期 24 小时。

## Ontology 本体中心

例如，顾客问「我上次买的鼠标还有货吗？」订单明细保存成交时的价格和数量，库存记录反映当前可售量。本体把两者通过同一个 SKU 关联起来，让查询可以从历史订单走到当前库存。

从 **运营后台 → 技术配置 → Ontology 本体** 进入。配置管理口令后使用口令或管理员账号访问。默认开发端口的入口为 [本体中心](http://127.0.0.1:5173/#admin/ontology)。

[Python 本体模块](backend/src/ontology) 通过 Pydantic 约束模型，按需将商城数据投影成 12 类对象。来源、字段和连接键由后端注册。管理员可以拖动 React Flow 节点、新增基于已有来源的对象、选择属性与显示名、增删支持的关系。保留内置对象和标识字段。单仓使用 MAIN，商品按款式组聚合，独立 SKU 自成一款。Payment 表示已入账的收支流水。

```mermaid
flowchart LR
    Customer --> Order
    Customer --> Ticket
    Order --> OrderItem --> SKU --> Product
    SKU --> Inventory --> Warehouse
    Order --> Payment
    Order --> AfterSale
    Order --> Shipment
    Order --> Coupon
```

1. 在关系图选择 Order，进入「对象查询」。按 id 输入订单号，沿 OrderItem → SKU → Inventory 关联，查询所购规格的可售量及待付款预占量。支持双向遍历，最多四步，按对象去重。
2. 在「动作与规则」配置补货周期、召回门槛、调库存和降价限制，校验后发布。编辑保存在当前页面内，切换后台模块前请发布。版本管理可加载旧版本，重新发布会生成新版本。多人编辑冲突时服务端拒绝过期提交。
3. 管理员在查询结果确认发货、调库存和调价。后端在同一事务中校验版本及原值或订单状态。配置限制作用于本体入口，常规商品编辑和履约入口沿用原有业务规则。创建订单、取消、申请与审核售后、创建优惠券通过动作目录进入原流程。
4. 在「商城运营 → 经营分析」运行报表，或输入「哪些商品需要补货」「KB-01 降价 10% 有什么影响」「会员召回」。演示模式按关键词调用固定报表。DSH 模式启动独立的只读经营助手，通过 MCP 读取模型、查询关联数据和运行分析。顾客导购只能在公开商品与本人订单范围内查询本体。营销建议需人工审核和创建优惠券。

| 分析 | 依据 |
| --- | --- |
| 销售对比 | 最近 7 天与前 7 天付款商品原价合计，按建单时间归属，保留后续退款商品 |
| 补货建议 | 最近 30 天净销量 × 覆盖天数 ÷ 30，向上取整后扣减可售库存 |
| 会员召回 | 最近 90 天扣除已受理退款的消费额和最后购买时间，会员编号脱敏 |
| 交叉推荐 | 同一 30 天窗口内买过指定 SKU、未购买目标 SKU 的会员 |
| 退货分析 | 近 30 天付款订单中退回及批准取消件数占比，原因按关键词归类 |
| 降价模拟 | 根据购物车、草稿和未过期优惠码计算门槛影响，已提交订单保留成交价 |

本体版本以 JSON 保存到 SQLite 或 PostgreSQL，版本 0 是内置定义。业务数据实时读取，恢复模型仅恢复配置。报表面向单店小规模数据，采用固定统计口径，补货为历史均值估算。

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

### 从导购到成交

```mermaid
sequenceDiagram
    actor C as 顾客
    participant A as AI 导购
    participant B as Python 订单模块
    participant D as 数据库
    C->>A: 帮我下单 2 个无线鼠标
    A->>B: 请求生成草稿
    B-->>C: 返回草稿，等待确认
    C->>B: 填写地址、应用优惠并提交预览版本
    B->>D: 事务内复核价格和库存
    alt 预览有效且有货
        B->>D: 扣减库存、保存成交快照
        B-->>C: 返回待付款订单
    else 价格发生变化或缺货
        B-->>C: 提示重新核对商品
    end
```

### 对话编排

游客对话保存在浏览器，登录账号保留最近 50 轮对话，刷新时从服务端同步。每条消息附带最近十条历史。单个后端进程可并行处理四个会话，同一顾客同一时间处理一条消息。页面通过 NDJSON 展示运行进度和最终回复，停止等待后已启动的后台任务可能继续执行到完成或超时。FastAPI 校验输入和读取已启用的扩展配置。DSH 模式下，后端通过 Python SDK 为每轮启动一个 `sdk-minimal` 进程，等待该轮结束后关闭进程。DSH 负责调用模型、执行模型选中的工具，并将工具结果交回模型生成回复。

内置订单工具由 Python MCP 服务以 `OrderChat` 命名空间提供。订单助手可调用 `list_products` 查看商品与价格，调用 `create_order_draft` 生成草稿，以及通过 `get_order` 或 `list_orders` 查询已确认订单。工具进程和 FastAPI 共用订单业务模块与数据库。Cordis 挂载内置工具和已启用的扩展，默认的 Shell、文件和目录操作工具处于停用状态。

### 订单与数据

顾客可以从购物车结算，也可以用 AI 生成的草稿结算。提交时，FastAPI 在同一个数据库事务内重新校验商品、数量和结算预览版本，扣减可售库存并保存价格快照。重复提交同一个结算请求会返回同一笔订单。

订单从 **待付款 → 待发货 → 待收货 → 已完成** 流转。待付款订单保留 30 分钟，取消或超时后释放库存和优惠券名额。应用启动及运行时每隔约 30 秒清理到期订单。升级前已存在的待付款订单从首次升级起获得 30 分钟付款期。访客购物车和订单通过当前浏览器的会话隔离，运营后台可以查看全部订单。收货信息在结算页填写，订单工具向 DSH 返回商品、物流、订单与售后状态等摘要。

商品、购物车、订单、售后、库存流水和扩展配置保存在 `backend/data/orders.sqlite`。启动时会扩展旧版数据库表结构，旧订单保留在运营后台。DSH 会话日志保存在 `backend/data/dsh/`。启用 DSH 模式后，对话上下文会发送至配置的模型服务。

### 库存与售后

- **库存流水**记录初始入库、后台调整、下单扣减、取消回补和退货入库。每笔变动显示 SKU、变动前后库存和来源，涉及订单或售后时会附上对应编号。升级时现有库存记为「升级期初库存」。
- **付款后取消**由顾客在「我的订单」申请。审核期间暂停发货，后台批准时按原订单实付额记录模拟退款并回补库存。驳回后可以继续发货。
- **按件退货**由顾客对已发货或已完成订单发起。运营批准时填写退货收件信息，顾客提交退货运单，运营验收时选择商品能否重新销售。每次可按 SKU 选择退货数量，按成交商品金额比例分摊优惠，以累计金额差处理分币余数。最后一批退完时退回原运费。每笔申请按实际验收的可售件数回库。

库存、订单状态、售后状态和对应流水在同一个数据库事务提交。重复审核和验收不会重复退款或入库。退货验收流程参考了 Medusa 的收货与可售库存处理。[Medusa 退货管理](https://docs.medusajs.com/user-guide/orders/returns)

## 代码结构与验证

| 路径 | 用途 |
| --- | --- |
| [`storefront.jsx`](frontend/src/storefront.jsx)、[`admin.jsx`](frontend/src/admin.jsx) | 商城、结算、我的订单与运营后台 |
| [`app.py`](backend/src/app.py)、[`settings.py`](backend/src/settings.py) | FastAPI 请求处理与环境配置 |
| [`catalog.py`](backend/src/catalog.py)、[`cart.py`](backend/src/cart.py)、[`orders.py`](backend/src/orders.py) | 商品库存、购物车、结算与订单状态 |
| [`after_sales.py`](backend/src/after_sales.py)、[`operations.jsx`](frontend/src/operations.jsx) | 售后审核与验收、运营库存流水和售后界面 |
| [`dsh.py`](backend/src/dsh.py)、[`order-tools.patch.yml`](backend/src/order-tools.patch.yml) | Python SDK 对话编排、扩展装配与订单助手提示词 |
| [`order_tools.py`](backend/src/order_tools.py) | Python MCP 服务和内置订单工具 |
| [`extensions.py`](backend/src/extensions.py)、[`mcp.py`](backend/src/mcp.py) | 扩展配置校验、持久化及 MCP 连接测试 |
| [`accounts.py`](backend/src/accounts.py)、[`management.jsx`](frontend/src/management.jsx) | 会话、角色、客服工单和经营看板 |
| [`payments.py`](backend/src/payments.py)、[`migrations.py`](backend/src/migrations.py) | 支付渠道、异步退款、超时释放和表结构升级 |
| [`ontology`](backend/src/ontology)、[`ontology.jsx`](frontend/src/ontology.jsx) | 模型、对象遍历、分析报表与图谱编辑 |
| [`demo.py`](backend/src/demo.py) | 无密钥演示 |

```bash
npm test          # 商城、库存、售后和扩展管理
npm run test:dsh  # 本地模拟模型驱动真实 DSH，验证订单、MCP 与 Skill
npm run build     # 生成 frontend/dist
npm start         # 本机预览构建后的前端和 API
```

业务设计参考了 Saleor 将购物车信息汇总至结算的流程，以及 Medusa 在下单和取消时处理可售库存的思路。[Saleor Checkout](https://docs.saleor.io/developer/checkout/overview) · [Medusa Reservations Lifecycle](https://docs.medusajs.com/resources/commerce-modules/inventory/reservations-lifecycle)

本项目使用 [MIT License](LICENSE)。
