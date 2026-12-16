![DSH Commerce · DeepSeek Harness](docs/cover.svg)

# DSH Commerce · AI-powered commerce

[![CI](https://github.com/Cai123-a/dsh-order-chat/actions/workflows/ci.yml/badge.svg)](https://github.com/Cai123-a/dsh-order-chat/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Cai123-a/dsh-order-chat)](https://github.com/Cai123-a/dsh-order-chat/releases/latest)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)](backend/requirements.txt)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-0878cf)](compose.yaml)
[![License MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[中文](README.md) · [Demo](#demo) · [Screenshots](#screenshots) · [Quick start](#quick-start) · [Documentation](#documentation) · [Changelog](CHANGELOG.md)

An open-source, single-store application built with **DeepSeek Harness, Python, FastAPI and React**. Shoppers draft orders in chat and confirm them at checkout. Staff can follow a purchased item back to its SKU, inspect live stock and review replenishment estimates.

**No API key required for the demo.** Local rules handle sample queries and SQLite stores the data. The interface and demo prompts are in Chinese.

## Demo

The customer asks for two wireless mice and applies a coupon at checkout. The last scene shows how an operator inspects the SKU in the ontology editor.

![Product search, order draft, checkout and the SKU graph](docs/demo.gif)

## Features

| Area | Capabilities |
| --- | --- |
| Shopping assistant | Filter by budget, check stock, draft orders and look up the shopper’s shipments |
| Commerce | Product variants, cart, coupons, fulfillment, partial returns and restocking |
| Administration | Staff roles, support tickets, payment records, stock history and audit logs |
| Analytics | Sales comparisons, replenishment, customer reactivation, cross-selling, returns and markdown simulations |
| Ontology | Explore 12 built-in object types and 11 relationships, query linked records and publish versioned rules |
| MCP and Skills | Test integrations, import Markdown instructions and limit access by audience |

## Screenshots

Select an image for the full view. See also [importing a Skill](docs/screenshots/skills.png).

| Storefront | Shopping assistant |
| --- | --- |
| [![Storefront](docs/screenshots/store.png)](docs/screenshots/store.png) | [![Shopping assistant](docs/screenshots/ai-guide.png)](docs/screenshots/ai-guide.png) |

| Operations dashboard | Restocking report |
| --- | --- |
| [![Operations dashboard](docs/screenshots/operations.png)](docs/screenshots/operations.png) | [![Restocking report](docs/screenshots/analytics.png)](docs/screenshots/analytics.png) |

| Ontology editor | MCP connection test |
| --- | --- |
| [![Ontology editor](docs/screenshots/ontology.png)](docs/screenshots/ontology.png) | [![MCP connection test](docs/screenshots/mcp.png)](docs/screenshots/mcp.png) |

## Architecture

DeepSeek Harness orchestrates model and tool calls. MCP connects business services. Skills supply reusable instructions. The ontology links data across domains. For example, checking stock for a past purchase follows `Order → OrderItem → SKU → Inventory`.

```mermaid
flowchart TD
    UI["Storefront and admin"] --> API["Python · FastAPI"]
    API --> Orders["Order service"]
    API --> DSH["DeepSeek Harness"]
    DSH <--> Model["DeepSeek"]
    Skills["Skills"] --> DSH
    DSH --> MCP["MCP"]
    MCP --> Tools["Product and order tools"]
    Tools --> Orders
    MCP --> Graph["Ontology and reporting"]
    API --> Graph
    MCP --> Ext["External MCP"]
    Orders --> DB[("SQLite / PostgreSQL")]
    Graph --> DB
```

The built-in assistant prepares drafts. The order service validates prices and stock at checkout. The analytics assistant is read-only. External MCP services must enforce their own permissions.

## Quick start

With Git, Docker and Compose 2.24+, run the following commands. Alternatively, extract the [latest source archive](https://github.com/Cai123-a/dsh-order-chat/releases/latest) and run only the last command from the project root.

```bash
git clone https://github.com/Cai123-a/dsh-order-chat.git
cd dsh-order-chat
docker compose up --build -d --wait
```

1. Open the local [shopping assistant](http://127.0.0.1:5173/#chat) and paste `帮我下单 2 个无线鼠标` to draft an order for two mice.
2. Select **去结算**, enter a test address and apply `WELCOME10`. With the original catalog, the ¥10 discount offsets the ¥10 shipping fee and the total is ¥178.
3. Submit the order, select **模拟付款** under **我的订单** and check the [operations dashboard](http://127.0.0.1:5173/#admin/report). To check recent orders in chat, send `查询最近订单`.

Stop with `docker compose down`. The named volume keeps order data separate from local development.

> [!IMPORTANT]
> Use test data on a trusted local machine. With `STORE_ADMIN_TOKEN` unset, signed-out visitors can access the demo admin panel. Payments are simulated or use Stripe test mode. Staff enter shipping details manually. [Security policy](SECURITY.md)

## Technology and development

The frontend uses React, Vite and React Flow. The backend uses Python 3.11+, FastAPI and Pydantic with SQLite or PostgreSQL. For source development, clone the repository, enter its root and use Python 3.12 and Node.js 24.9+.

<details>
<summary>Run locally without Docker</summary>

Create and activate a virtual environment in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On macOS or Linux, use the following commands instead.

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install both sets of dependencies and start the application from the repository root.

```bash
python -m pip install -r backend/requirements.txt
npm ci
npm run dev
```

Open the [store](http://127.0.0.1:5173). Vite proxies requests to FastAPI on port 3030. The backend creates `backend/data/orders.sqlite` and seeds four products on first launch.

</details>

### Optional model configuration

Copy [.env.example](.env.example) to `.env` if you have no existing configuration. Set `CHAT_MODE=dsh` and `DEEPSEEK_API_KEY` and restart the app. For Docker, recreate the container with `docker compose up -d --force-recreate --wait`. Set `CHAT_MODE=demo` to force local rules. In DSH mode, prompts and tool results may reach the model provider.

Manage MCP servers and Skills under **运营后台 → 技术配置**. Only use trusted stdio programs, which run with the backend user’s permissions.

## Verification

Run the following checks with the virtual environment active and dependencies installed. The DSH suite runs a local model fixture against the real runtime.

```bash
npm test
npm run test:dsh
npm run build
```

## Documentation

The detailed guides are in Chinese.

- [Commerce](docs/commerce.md) · [Ontology and analytics](docs/ontology.md)
- [Architecture](docs/architecture.md) · [Development](docs/development.md) · [DSH, MCP and Skills](docs/ai.md)
- [Configuration and migration](docs/setup.md) · [FAQ](docs/faq.md)

## Roadmap and contributions

See the [roadmap](ROADMAP.md) for transaction reliability and assistant testing priorities. Read the [contribution guide](CONTRIBUTING.md) or [open an issue](https://github.com/Cai123-a/dsh-order-chat/issues/new/choose). Report sensitive issues via the [security policy](SECURITY.md).

## License

[MIT License](LICENSE)
