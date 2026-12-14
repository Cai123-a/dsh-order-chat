# DSH 订单对话脚手架

一个可复用的前后端分离示例。通过中文对话查看商品目录、生成订单草稿、查询已确认订单。项目使用 React + Vite、Express、SQLite，以及官方 DeepSeek Harness（DSH）TypeScript SDK。

## 快速开始

使用 **Node.js 24 LTS（24.9 或更新版本）** 和 npm。在项目根目录执行：

```bash
node -v
npm ci
npm run dev
```

打开 [http://127.0.0.1:5173](http://127.0.0.1:5173)。后端默认监听 `127.0.0.1:3030`，前端开发服务器代理 `/api`。首次启动会自动建表。

如果端口已被占用或被 Windows 保留，可在 `.env` 设置 `WEB_PORT=3175` 后重启，使用新端口访问页面。

没有配置 API Key 时，页面显示「演示模式」，使用本地规则处理示例请求。可以按以下顺序体验：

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
| `API_PORT` | `3030` | Express 本地端口 |
| `WEB_PORT` | `5173` | Vite 本地端口 |
| `DSH_TIMEOUT_MS` | `45000` | 单次 DSH 对话的超时阈值，单位为毫秒 |

`@deepseek-ai/dsh` 和 `@deepseek-ai/dsh-sdk-client` 固定为 `0.2.2-rc.5`，随 npm 依赖安装。升级时一起更新 DSH、SDK 和工具注册包，然后重新跑集成测试。[DeepSeek Harness 官方仓库](https://github.com/deepseek-ai/deepseek-harness) · [TypeScript SDK](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/sdk/client) · [DeepSeek Messages API](https://api-docs.deepseek.com/guides/anthropic_api/)

## 扩展管理

启动项目后，从侧栏进入 **扩展管理**，也可以直接打开 [http://127.0.0.1:5173/#extensions](http://127.0.0.1:5173/#extensions)。扩展安装后默认停用。启用、停用或卸载会应用到下一轮 DSH 对话。配置保存在 SQLite，重启后仍可使用。

### 安装 MCP

1. 点 **添加 MCP**，设置一个唯一标识，例如 `inventory`。
2. 选择 **Streamable HTTP** 并填入 MCP 地址，或选择 **stdio** 并填入可执行命令、逐行参数和可选的绝对工作目录。stdio 默认在后端数据目录启动。
3. 保存后点 **测试连接** 查看工具列表，再点 **启用**。DSH 把工具以服务标识为命名空间挂载，例如 `mcp__inventory__lookup`。

请求头或环境变量可传入 JSON 对象。凭据建议写在根目录 `.env`，在模块配置中用环境变量名引用，例如以下 HTTP 请求头：

```json
{"Authorization": "Bearer ${MCP_SERVICE_TOKEN}"}
```

设置或修改 `.env` 后重启后端。用仓库内的模拟 MCP 试用时，选择 stdio，命令填 `node`，参数填 `backend/test/mcp-fixture.js` 的绝对路径。该服务提供 `lookup` 工具。Windows 上也可以把 Node 可执行文件的绝对路径作为命令。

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

## 编排与订单状态

```mermaid
flowchart LR
    UI["React 对话界面"] -->|"发送消息"| API["Express API"]
    API -->|"TypeScript SDK · stdio"| DSH["DSH sdk-minimal"]
    DSH <-->|"Messages API"| Model["DeepSeek 模型"]
    DSH -->|"选择并执行"| Tool["订单工具插件"]
    Tool --> DB[("SQLite")]
    UI -->|"确认下单"| API
    API -->|"确认草稿"| DB
```

DSH 负责每轮的模型调用以及后续工具调用。应用通过 Cordis 补丁挂载订单插件，并关闭 SDK profile 默认的 Shell、文件及目录操作工具：

| 工具 | 用途 |
| --- | --- |
| `list_products` | 获取 SKU、商品名称和价格 |
| `create_order_draft` | 按 SKU 和数量生成草稿，金额由后端目录计算 |
| `get_order` | 按订单号查询已确认订单 |
| `list_orders` | 获取最近五笔已确认订单 |

草稿确认通过单独的 HTTP 请求提交。重复确认同一草稿会返回同一笔订单。目录价格以人民币分存储，确认后的订单保留商品和金额快照。

浏览器保存当前对话，发送时附带最近十条消息作为上下文。SQLite 订单库位于 `backend/data/orders.sqlite`，DSH 工作目录及会话日志位于 `backend/data/dsh/`。项目已忽略这些运行数据和 `.env`。配置真实模式后，对话内容会由 DSH 发送至配置的模型服务。

## HTTP 接口

| 方法和路径 | 用途 |
| --- | --- |
| `GET /api/health` | 查看当前模式和模型 |
| `GET /api/catalog` | 查询商品目录 |
| `POST /api/chat` | 传入 `{ "message": "帮我下单 2 个无线鼠标" }`，可选 `history`，返回 `reply`、`draft` 和配置相关的 `warnings` |
| `POST /api/drafts/:id/confirm` | 传入 JSON 空对象 `{}`，确认草稿并返回 `order` |
| `GET /api/orders` | 查询最近十笔已确认订单 |
| `GET /api/orders/:orderNo` | 按订单号获取详情 |
| `GET /api/extensions` | 列出扩展及其启用状态 |
| `POST /api/extensions` | 安装扩展。MCP 传入 `{ kind, name, config }`，Skill 传入 `{ kind, markdown }` |
| `PATCH /api/extensions/:kind/:name` | 用 `{ "enabled": true }` 启用或停用扩展 |
| `DELETE /api/extensions/:kind/:name` | 卸载扩展 |
| `POST /api/extensions/mcp/:name/test` | 传入 `{}`，测试连接并返回工具列表 |

`history` 的每一项为 `{ "role": "user", "content": "查看商品目录" }` 或对应的 `assistant` 消息。`draft` 没有值时返回 `null`。前端以草稿卡片上的确认按钮提交订单。

## 开发与构建

| 路径 | 用途 |
| --- | --- |
| `frontend/src/` | 对话页面、草稿卡片、商品和订单面板 |
| `backend/src/app.js` | HTTP 路由与环境配置 |
| `backend/src/orders.js` | 商品目录、金额校验和订单存储 |
| `backend/src/dsh.js` | SDK 进程生命周期和对话调用 |
| `backend/src/order-tools.js` | DSH 插件及工具定义 |
| `backend/src/order-tools.patch.yml` | DSH profile 覆盖及订单助手提示词 |
| `backend/src/extensions.js` | MCP 和 Skill 的配置校验与持久化 |
| `backend/src/extension-routes.js` | 扩展管理与 MCP 连接测试 |
| `backend/src/demo.js` | 无密钥演示 |

```bash
npm test          # 订单服务、演示 HTTP 流程和扩展管理
npm run test:dsh  # 本地模拟模型驱动真实 DSH，验证订单、MCP 与 Skill
npm run build     # 生成 frontend/dist
npm start         # 本机预览构建后的前端和 API
```

复用项目时，在 `orders.js` 替换目录和订单存储，在 `order-tools.js` 注册业务工具，再更新提示词和 HTTP 路由。默认服务面向本地单用户开发。部署给多用户时，应在 API 层加入认证和用户级订单隔离。

## 发布为 GitHub 模板

在 GitHub 创建空仓库后，从项目根目录执行（将 `YOUR_USER` 替换为你的 GitHub 用户名）：

```bash
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/YOUR_USER/dsh-order-chat.git
git push -u origin main
```

在 GitHub 的仓库设置中勾选 **Template repository** 后，其他用户可通过 **Use this template** 复制脚手架。仓库已配置 GitHub Actions，在推送和拉取请求中运行测试和前端构建。

本项目使用 [MIT License](LICENSE)。
