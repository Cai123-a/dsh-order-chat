# DSH AI 桌面商城

一个以 **Python + FastAPI** 为后端、**React + Vite** 为前端的单店 AI 商城。顾客可以浏览商品、加购、结算和追踪订单，运营人员可以管理商品库存、录入发货和安装 MCP、Skill。AI 导购通过 **DeepSeek Harness Python SDK** 查询实时商品和订单，帮顾客筛选商品并准备可结算的草稿。

[快速开始](#快速开始) · [系统截图](#系统截图) · [商城业务](#商城业务) · [项目架构](#项目架构) · [扩展管理](#扩展管理)

## 系统截图

### AI 导购与订单草稿

在本地演示模式下，顾客先按单价筛选键盘和鼠标，再让导购生成订单草稿。核对商品、数量和合计金额后，点击「去结算」填写收货信息。

![AI 导购展示键盘和鼠标的单价与库存，并生成合计 388 元的待确认订单草稿](docs/screenshots/ai-guide.png)

### Ontology 关系图谱

在「运营后台 → 技术配置 → Ontology 本体」选中商品规格（SKU），可以看到订单明细如何关联商品和库存。右侧面板列出对应的数据源和关联字段。

![本体中心展示 12 个业务对象和 11 条关系，选中的 SKU 节点连接订单明细、商品和库存](docs/screenshots/ontology.png)

## 商城业务

| 顾客 | 运营 | AI 导购 |
| --- | --- | --- |
| 搜索商品、筛选分类、按价排序 | 新增或编辑商品、调整价格和可售库存、上下架 | 按用途和预算找商品，查询价格与库存 |
| 加购、填写收货信息、应用优惠码并结算 | 查看订单、录入承运商和运单号 | 生成订单草稿，顾客可从对话进入结算 |
| 模拟付款、取消待付款订单、查看物流并确认收货 | 安装、测试和启停 MCP 服务与 Skill | 按订单号查询状态和物流 |
| 申请付款后取消或按件退货，查看售后进度 | 筛选库存流水、审核售后、逐项验收退货并核对退款 | 查询订单售后状态与退款金额 |
| 注册登录、保存默认地址、收货后评价、提交客服工单 | 管理员工角色、查看操作记录、回复工单、创建优惠券 | 按游客、登录用户和员工分配可用扩展 |

首次启动会导入四件示例商品。默认运费 ¥10，商品小计满 ¥299 免运费。优惠码 `WELCOME10` 在商品小计满 ¥100 时减 ¥10。付款由本地按钮模拟，发货时手工录入运单号。

## Ontology 本体中心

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

### 扩展设计

扩展管理支持安装、启停、使用范围、卸载和恢复。停用时可调整为含游客、仅登录用户或仅员工，启用前核对使用范围。卸载会在数据库中保留原配置，恢复后默认停用。配置凭据请使用专用环境变量。扩展安装后默认停用，启用后从下一轮 DSH 对话生效。MCP 适合接入库存、物流等能够查询或执行操作的服务。Skill 适合把业务步骤、回复格式和领域约定整理成可复用的 Markdown 指令。

## 快速开始

后端使用 **Python 3.11+**，推荐 Python 3.12。前端使用 **Node.js 24 LTS（24.9 或更新版本）** 和 npm。

在项目根目录创建并激活 Python 虚拟环境。Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
```

激活虚拟环境后，安装依赖并启动前后端：

```bash
python -m pip install -r backend/requirements.txt
npm ci
npm run dev
```

打开 [http://127.0.0.1:5173](http://127.0.0.1:5173)。Vite 会把请求代理到本机 Python 服务。首次启动会自动建表。只启动后端时，激活虚拟环境后运行 `python -m backend`，服务默认监听 `127.0.0.1:3030`。

如果端口已被占用或被 Windows 保留，可在 `.env` 设置 `WEB_PORT=3175` 后重启，使用新端口访问页面。

默认配置下，未填写 API Key 时会进入「演示模式」，用本地规则处理示例请求。可以按以下顺序体验：

1. 在商城选择商品加入购物车，或打开 **AI 导购**，发送「帮我下单 2 个无线鼠标」生成草稿。
2. 进入结算页，填写测试收货信息并提交。到 **我的订单** 点击 **模拟付款**。
3. 在 **运营后台 → 商城运营 → 订单履约** 录入测试运单，再回到 **我的订单** 查看物流、确认收货。
4. 回到导购，发送「查询最近订单」或带上刚生成的订单号。
5. 在 **我的订单** 对已付款订单申请取消，或对已发货订单申请退货。到 **运营后台 → 商城运营 → 售后管理** 审核，并在 **库存流水** 查看对应变动。

应用默认监听本机回环地址。可在 `.env` 设置 `STORE_ADMIN_TOKEN` 并重启，为运营后台及扩展管理启用口令。未配置时可以直接操作本地演示后台。首次使用时可在「账号」注册。注册或登录会合并该浏览器当前游客的购物车与订单，登录会话有效期 24 小时。账号页支持保存默认地址、查看成长值和提交工单。

## 运营与权限

初次配置建议先填好 `STORE_ADMIN_TOKEN`。在「账号」注册员工后退出登录，使用管理口令进入「运营后台 → 系统管理 → 账号与审计」，给员工分配角色。修改角色会让原会话失效。口令留空时，未登录访问者拥有演示后台权限，仅适合可信的本地环境。

| 角色 | 常用操作 |
| --- | --- |
| 商品运营 | 管理 SKU、款式组和规格，查看库存流水，按门槛、名额和有效期发放满减码 |
| 仓配 | 按状态或订单号检索、发货、核对库存流水 |
| 售后客服 | 查看订单，审核售后、质检退货、处理工单 |
| 财务 | 查看累计测试收支和待核对记录，导出最近 200 笔流水 |
| 管理员 | 全部管理功能，包括员工授权、操作记录以及 MCP 与 Skill 发布 |

## 数据库升级

默认使用 SQLite。首次启动会升级表结构，升级前请停服并备份 `backend/data`。可选用独立 PostgreSQL 数据库，在根目录 `.env` 设置 `STORE_POSTGRES_DSN` 和 `STORE_ADMIN_TOKEN`。新店直接启动即可。已有 SQLite 数据时，在首次启动 PostgreSQL 版前执行下列命令。

```bash
python -m backend.migrate backend/data/orders.sqlite
```

迁移工具先复制 SQLite 快照，再在临时副本上升级。目标库须为空，导入时核对各表行数和订单金额、库存、收支合计。用户需要重新登录。切回 SQLite 前需确认目标库没有新增交易。PostgreSQL 版使用事务级咨询锁串行处理跨表交易。

## 支付演练

默认使用本地模拟支付。可选用 Stripe Checkout 测试模式，在 `.env` 配置 `STRIPE_TEST_KEY`、`STRIPE_WEBHOOK_SECRET`、`STORE_ADMIN_TOKEN` 和实际前端端口 `WEB_PORT`。使用 Stripe CLI 将测试事件转发至本机后端，签名密钥使用该监听会话输出的值。

```bash
stripe listen --events checkout.session.completed --forward-to http://127.0.0.1:3030/api/stripe/events
```

服务端核对签名、订单号、币种和金额，按支付会话去重。后台定时查询未完成支付和退款状态。逾期到账进入退款队列，订单保持关闭。渠道退款成功后写入负数流水。请求连续失败 20 次的退款需要人工核对，可在经营看板查看未完成记录。测试期间保持原渠道配置直到全部交易完成。[Stripe Checkout](https://docs.stripe.com/api/checkout/sessions/create) · [事件签名](https://docs.stripe.com/webhooks/signature) · [退款](https://docs.stripe.com/api/refunds/create)

当前定位为本地单仓测试商城。物流依赖人工录单，支付仅支持模拟与测试渠道。第三方 stdio MCP 以本机权限启动，限受信任的扩展。公开部署前还要落实运行隔离、独立员工认证策略、备份恢复演练和线上支付及物流联调。

## 接入 DeepSeek Harness

将 `.env.example` 复制为根目录的 `.env`（PowerShell 使用 `Copy-Item .env.example .env`，Bash 使用 `cp .env.example .env`）。填写自己的 [DeepSeek API Key](https://platform.deepseek.com/api_keys)，然后重启应用。

```dotenv
CHAT_MODE=dsh
DEEPSEEK_API_KEY=填写你的密钥
DSH_MODEL=deepseek-flash
```

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `CHAT_MODE` | `auto` | `auto` 有密钥即用 DSH，`dsh` 强制使用 DSH，`demo` 强制使用本地演示 |
| `DEEPSEEK_API_KEY` | 空 | 后端读取的 DeepSeek 凭据 |
| `DSH_MODEL` | `deepseek-flash` | DSH 调用的模型 ID |
| `DEEPSEEK_BASE_URL` | 官方地址 | 自定义服务须兼容 Anthropic Messages，例如 `http://127.0.0.1:9000` |
| `API_PORT` | `3030` | FastAPI 本地端口 |
| `WEB_PORT` | `5173` | Vite 本地端口 |
| `DSH_TIMEOUT_MS` | `45000` | 单次 DSH 对话的超时阈值，单位为毫秒 |

`deepseek-harness-sdk` 固定为 `0.2.3a3`，随 Python 依赖安装匹配的 DSH 运行时。升级 SDK 后可运行 `npm run test:dsh` 验证工具与 Skill 的接入。`npm` 负责 React 前端依赖与联合启动脚本。[DeepSeek Harness 官方仓库](https://github.com/deepseek-ai/deepseek-harness) · [Python SDK](https://github.com/deepseek-ai/deepseek-harness/tree/master/python/sdk) · [DeepSeek Messages API](https://api-docs.deepseek.com/guides/anthropic_api/)

## 扩展管理

启动项目后，进入 **运营后台 → 技术配置**，选择 **MCP 服务** 或 **Skills**，也可以直接打开 [http://127.0.0.1:5173/#extensions](http://127.0.0.1:5173/#extensions)。

### 安装 MCP

1. 点 **添加 MCP**，设置一个唯一标识，例如 `inventory`。
2. 选择 **Streamable HTTP** 并填入 MCP 地址，或选择 **stdio** 并填入可执行命令、逐行参数和可选的绝对工作目录。stdio 默认在后端数据目录启动。
3. 保存后点 **测试连接** 查看工具列表，再点 **启用**。DSH 把工具以服务标识为命名空间挂载，例如 `mcp__inventory__lookup`。

请求头或环境变量可传入 JSON 对象。凭据建议写在根目录 `.env`，在模块配置中用环境变量名引用，例如以下 HTTP 请求头：

```json
{"Authorization": "Bearer ${MCP_SERVICE_TOKEN}"}
```

设置或修改 `.env` 后重启后端。用仓库内的模拟 MCP 试用时，选择 stdio，命令填虚拟环境中 Python 可执行文件的绝对路径，参数填 `backend/test/mcp_fixture.py` 的绝对路径。该服务提供 `lookup` 工具。

本后台随项目监听本机回环地址。stdio 服务以运行后端的用户身份启动，MCP 工具的业务权限由服务自己控制。仅接入你信任的服务。测试连接只读取服务身份和工具列表。

### 导入 Skill

在 **Skills** 页签点 **导入 Skill**，上传或粘贴带 YAML 元数据的 `SKILL.md`，安装后点 **启用**。例如：

```markdown
---
name: order-summary
description: 为客户整理已确认订单的摘要
---

先用订单工具核对订单号、商品和金额，再用三行中文总结。
```

DSH 会让模型发现并按需加载可自动调用的 Skill。也可在对话中输入 `/order-summary 帮我整理最近一笔订单`。元数据支持 `disable-model-invocation: true` 和 `user-invocable: false` 来控制调用方式。本版导入单文件 Markdown 指令。带有附属脚本或资源目录的 Skill 需要额外的资源加载实现。

演示模式支持安装、管理和测试 MCP 连接。让助手调用扩展时，在 `.env` 配置 API Key 并启用 DSH 模式。[DSH MCP 客户端](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/mcp/mcp-client) · [DSH Skill 工具](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/skill/tool-skill)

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
| [`demo.py`](backend/src/demo.py) | 无密钥演示 |

```bash
npm test          # 商城、库存、售后和扩展管理
npm run test:dsh  # 本地模拟模型驱动真实 DSH，验证订单、MCP 与 Skill
npm run build     # 生成 frontend/dist
npm start         # 本机预览构建后的前端和 API
```

业务设计参考了 Saleor 将购物车信息汇总至结算的流程，以及 Medusa 在下单和取消时处理可售库存的思路。[Saleor Checkout](https://docs.saleor.io/developer/checkout/overview) · [Medusa Reservations Lifecycle](https://docs.medusajs.com/resources/commerce-modules/inventory/reservations-lifecycle)

本项目使用 [MIT License](LICENSE)。
