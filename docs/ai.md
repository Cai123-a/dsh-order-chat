# AI 导购与扩展配置

[返回首页](../README.md) · [接入 DSH](#接入-deepseek-harness) · [安装 MCP](#安装-mcp) · [导入 Skill](#导入-skill)

| 需求 | 选择 | 验证方式 |
| --- | --- | --- |
| 用示例商品跑通订单 | 演示模式 | 输入「帮我下单 2 个无线鼠标」，查看草稿 |
| 用自然语言选品和查单 | DSH | 配置密钥并重启，确认页面处于 DSH 模式 |
| 查询外部仓库库存 | MCP 服务 | 测试连接检查工具列表，再从授权用户的对话验证调用 |
| 规定订单摘要的格式 | Skill | 在有订单的会话中使用下文的 `/order-summary` |

启用 DSH 后，对话上下文和工具返回的内容可能发送到配置的模型服务。请使用测试数据验证扩展。已有 `.env` 时直接修改需要的字段，保留原有配置。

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

### 扩展设计

扩展管理支持安装、启停、使用范围、卸载和恢复。停用时可调整为含游客、仅登录用户或仅员工，启用前核对使用范围。卸载会在数据库中保留原配置，恢复后默认停用。配置凭据请使用专用环境变量。扩展安装后默认停用，启用后从下一轮 DSH 对话生效。MCP 适合接入库存、物流等能够查询或执行操作的服务。Skill 适合把业务步骤、回复格式和领域约定整理成可复用的 Markdown 指令。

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

![测试内置 MCP 示例的连接和工具列表](screenshots/mcp.png)

### 导入 Skill

![在 Skills 页签导入 Markdown 指令](screenshots/skills.png)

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
