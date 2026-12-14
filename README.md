# DSH AI 桌面商城

一个以 **Python + FastAPI** 为后端、**React + Vite** 为前端的单店 AI 商城。顾客可以浏览商品、加购、结算和追踪订单，运营人员可以管理商品库存、录入发货和安装 MCP、Skill。AI 导购通过 **DeepSeek Harness Python SDK** 查询实时商品和订单，帮顾客筛选商品并准备可结算的草稿。

[快速开始](#快速开始) · [商城业务](#商城业务) · [项目架构](#项目架构) · [扩展管理](#扩展管理)

## 商城业务

| 顾客 | 运营 | AI 导购 |
| --- | --- | --- |
| 搜索商品、筛选分类、按价排序 | 新增或编辑商品、调整价格和可售库存、上下架 | 按用途和预算找商品，查询价格与库存 |
| 加购、填写收货信息、应用优惠码并结算 | 查看订单、录入承运商和运单号 | 生成订单草稿，顾客可从对话进入结算 |
| 模拟付款、取消待付款订单、查看物流并确认收货 | 安装、测试和启停 MCP 服务与 Skill | 按订单号查询状态和物流 |
| 申请付款后取消或整单退货，查看售后进度 | 筛选库存流水、审核售后、验收退货和模拟退款 | 查询订单售后状态与退款金额 |

首次启动会导入四件示例商品。默认运费 ¥10，商品小计满 ¥299 免运费。优惠码 `WELCOME10` 在商品小计满 ¥100 时减 ¥10。付款由本地按钮模拟，发货时手工录入运单号。

## 技术栈

| 层 | 技术 | 职责 |
| --- | --- | --- |
| 前端 | JavaScript / JSX、React、Vite | 商品、购物车、结算、订单、AI 导购与后台 |
| 后端 | **Python 3.11+、FastAPI、Uvicorn、Pydantic** | 接收请求、校验输入、处理订单并管理扩展 |
| AI 编排 | 官方 DeepSeek Harness Python SDK、Cordis、MCP Python SDK | 启动 DSH 运行时，加载 Skill，连接内置和外部工具 |
| 数据存储 | SQLite（Python 标准库 `sqlite3`） | 保存订单、金额快照及 MCP、Skill 的配置和启用状态 |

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
    Backend -->|"读写扩展配置"| DB[("SQLite")]
    Orders -->|"读写订单"| DB
```

### 对话编排

浏览器在本地保存当前对话，并随每条新消息发送最近十条历史。FastAPI 校验输入和读取已启用的扩展配置。DSH 模式下，后端通过 Python SDK 为每轮启动一个 `sdk-minimal` 进程，等待该轮结束后关闭进程。DSH 负责调用模型、执行模型选中的工具，并将工具结果交回模型生成回复。

内置订单工具由 Python MCP 服务以 `OrderChat` 命名空间提供。订单助手可调用 `list_products` 查看商品与价格，调用 `create_order_draft` 生成草稿，以及通过 `get_order` 或 `list_orders` 查询已确认订单。工具进程和 FastAPI 共用订单业务模块与数据库。Cordis 挂载内置工具和已启用的扩展，默认的 Shell、文件和目录操作工具处于停用状态。

### 订单与数据

顾客可以从购物车结算，也可以用 AI 生成的草稿结算。提交时，FastAPI 在同一个 SQLite 事务内重新校验商品、数量和结算预览版本，扣减可售库存并保存价格快照。重复提交同一个结算请求会返回同一笔订单。

订单从 **待付款 → 待发货 → 待收货 → 已完成** 流转。待付款订单还可以取消，库存随订单取消释放。访客购物车和订单通过当前浏览器的会话隔离，运营后台可以查看全部订单。收货信息在结算页填写，订单工具向 DSH 返回商品、物流、订单与售后状态等摘要。

商品、购物车、订单、售后、库存流水和扩展配置保存在 `backend/data/orders.sqlite`。启动时会扩展旧版数据库表结构，旧订单保留在运营后台。DSH 会话日志保存在 `backend/data/dsh/`。启用 DSH 模式后，对话上下文会发送至配置的模型服务。

### 库存与售后

- **库存流水**记录初始入库、后台调整、下单扣减、取消回补和退货入库。每笔变动显示 SKU、变动前后库存和来源，涉及订单或售后时会附上对应编号。升级时现有库存记为「升级期初库存」。
- **付款后取消**由顾客在「我的订单」申请。审核期间暂停发货，后台批准时按原订单实付额记录模拟退款并回补库存。驳回后可以继续发货。
- **整单退货**由顾客对已发货或已完成订单发起。运营批准时填写退货收件信息，顾客提交退货运单，运营验收时选择商品能否重新销售。模拟退款按原订单实付额记录，可售商品在验收后回补库存。

库存、订单状态、售后状态和对应流水在同一个 SQLite 事务提交。重复审核和验收不会重复退款或入库。退货验收流程参考了 Medusa 的收货与可售库存处理。[Medusa 退货管理](https://docs.medusajs.com/user-guide/orders/returns)

### 扩展设计

扩展管理支持安装、启停和卸载。扩展安装后默认停用，启用后从下一轮 DSH 对话生效。MCP 适合接入库存、物流等能够查询或执行操作的服务。Skill 适合把业务步骤、回复格式和领域约定整理成可复用的 Markdown 指令。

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
3. 在 **运营后台 → 订单履约** 录入测试运单，再回到 **我的订单** 查看物流、确认收货。
4. 回到导购，发送「查询最近订单」或带上刚生成的订单号。
5. 在 **我的订单** 对已付款订单申请取消，或对已发货订单申请退货。到 **运营后台 → 售后管理** 审核，并在 **库存流水** 查看对应变动。

应用默认监听本机回环地址。可在 `.env` 设置 `STORE_ADMIN_TOKEN` 并重启，为运营后台及扩展管理启用口令。未配置时可以直接操作本地演示后台。顾客订单与购物车绑定当前浏览器，适合单店本地运行。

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

启动项目后，从侧栏进入 **扩展管理**，也可以直接打开 [http://127.0.0.1:5173/#extensions](http://127.0.0.1:5173/#extensions)。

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
| [`demo.py`](backend/src/demo.py) | 无密钥演示 |

```bash
npm test          # 商城、库存、售后和扩展管理
npm run test:dsh  # 本地模拟模型驱动真实 DSH，验证订单、MCP 与 Skill
npm run build     # 生成 frontend/dist
npm start         # 本机预览构建后的前端和 API
```

业务设计参考了 Saleor 将购物车信息汇总至结算的流程，以及 Medusa 在下单和取消时处理可售库存的思路。[Saleor Checkout](https://docs.saleor.io/developer/checkout/overview) · [Medusa Reservations Lifecycle](https://docs.medusajs.com/resources/commerce-modules/inventory/reservations-lifecycle)

本项目使用 [MIT License](LICENSE)。
