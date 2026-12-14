# DSH 订单对话脚手架

一个以 **Python + FastAPI** 为后端、**React + Vite** 为前端的 AI 订单对话脚手架。后端使用官方 **DeepSeek Harness Python SDK** 编排对话和工具调用，通过 SQLite 保存订单与扩展配置。用户可以用中文查看商品、准备订单并查询已确认订单，也可以在管理界面接入自己的 MCP 服务和 Skill。

[快速开始](#快速开始) · [项目架构](#项目架构) · [扩展管理](#扩展管理)

## 技术栈

| 层 | 技术 | 职责 |
| --- | --- | --- |
| 前端 | JavaScript / JSX、React、Vite | 对话、订单草稿确认、商品面板和扩展管理 |
| 后端 | **Python 3.11+、FastAPI、Uvicorn、Pydantic** | 接收请求、校验输入、处理订单并管理扩展 |
| AI 编排 | 官方 DeepSeek Harness Python SDK、Cordis、MCP Python SDK | 启动 DSH 运行时，加载 Skill，连接内置和外部工具 |
| 数据存储 | SQLite（Python 标准库 `sqlite3`） | 保存订单、金额快照及 MCP、Skill 的配置和启用状态 |

## 项目架构

```mermaid
flowchart LR
    Web["React 对话与扩展管理"] -->|"发送消息、确认草稿、管理扩展"| Backend["Python / FastAPI"]
    Backend -->|"通过 Python SDK 启动并装配扩展"| Harness["DSH sdk-minimal"]
    Harness <-->|"模型请求与工具调用"| Model["DeepSeek 模型"]
    Harness -->|"MCP · stdio"| Tools["Python 订单工具"]
    Tools -->|"生成草稿、查询订单"| Orders["Python 订单业务模块"]
    Harness -->|"调用 MCP 工具、加载 Skill"| Extensions["MCP 服务和 Skill"]
    Backend -->|"确认订单"| Orders
    Backend -->|"读写扩展配置"| DB[("SQLite")]
    Orders -->|"读写订单"| DB
```

### 对话编排

浏览器在本地保存当前对话，并随每条新消息发送最近十条历史。FastAPI 校验输入和读取已启用的扩展配置。DSH 模式下，后端通过 Python SDK 为每轮启动一个 `sdk-minimal` 进程，等待该轮结束后关闭进程。DSH 负责调用模型、执行模型选中的工具，并将工具结果交回模型生成回复。

内置订单工具由 Python MCP 服务以 `OrderChat` 命名空间提供。订单助手可调用 `list_products` 查看商品与价格，调用 `create_order_draft` 生成草稿，以及通过 `get_order` 或 `list_orders` 查询已确认订单。工具进程和 FastAPI 共用订单业务模块与数据库。Cordis 挂载内置工具和已启用的扩展，默认的 Shell、文件和目录操作工具处于停用状态。

### 订单与数据

订单先进入草稿状态。业务模块按目录校验 SKU 和数量，将每项金额按人民币分计算并写入 SQLite。用户在页面点击 **确认下单** 后，FastAPI 将草稿标记为已确认。重复确认会返回同一笔订单，查询只返回已确认的订单。记录保留商品和金额快照，后续调整商品目录时仍可查询下单时的数据。

订单和扩展配置保存在 `backend/data/orders.sqlite`，Python 后端可以直接读取旧版创建的数据库。DSH 会话日志保存在 `backend/data/dsh/`。启用 DSH 模式后，DSH 会将对话上下文发送至配置的模型服务。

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

1. 发送「查看商品目录」。
2. 发送「帮我下单 2 个无线鼠标」。
3. 检查商品和金额，点击「确认下单」，复制卡片上的正式订单号。
4. 发送「查询最近订单」，也可以直接点击右侧订单编号查看该笔订单。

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
| [`frontend/src/`](frontend/src/) | 对话页面、订单草稿和扩展管理 |
| [`app.py`](backend/src/app.py)、[`settings.py`](backend/src/settings.py) | FastAPI 请求处理与环境配置 |
| [`orders.py`](backend/src/orders.py)、[`database.py`](backend/src/database.py) | 商品和定价、订单存储与 SQLite 表结构 |
| [`dsh.py`](backend/src/dsh.py)、[`order-tools.patch.yml`](backend/src/order-tools.patch.yml) | Python SDK 对话编排、扩展装配与订单助手提示词 |
| [`order_tools.py`](backend/src/order_tools.py) | Python MCP 服务和内置订单工具 |
| [`extensions.py`](backend/src/extensions.py)、[`mcp.py`](backend/src/mcp.py) | 扩展配置校验、持久化及 MCP 连接测试 |
| [`demo.py`](backend/src/demo.py) | 无密钥演示 |

```bash
npm test          # 订单服务、演示 HTTP 流程和扩展管理
npm run test:dsh  # 本地模拟模型驱动真实 DSH，验证订单、MCP 与 Skill
npm run build     # 生成 frontend/dist
npm start         # 本机预览构建后的前端和 API
```

复用项目时，可以在 `orders.py` 替换商品目录与订单存储，在 `order_tools.py` 注册业务工具，再按业务调整提示词。默认服务面向本地单用户开发。

本项目使用 [MIT License](LICENSE)。
