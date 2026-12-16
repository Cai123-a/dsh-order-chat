![DSH AI Store · DeepSeek Harness](docs/cover.svg)

# DSH AI Store

[中文](README.md) · [Quick start](#quick-start) · [Architecture](#architecture) · [Contributing](CONTRIBUTING.md) · [Roadmap](ROADMAP.md)

[![CI](https://github.com/Cai123-a/dsh-order-chat/actions/workflows/ci.yml/badge.svg)](https://github.com/Cai123-a/dsh-order-chat/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Cai123-a/dsh-order-chat)](https://github.com/Cai123-a/dsh-order-chat/releases/latest)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)](backend/requirements.txt)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-0878cf)](compose.yaml)
[![License MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

A single-store commerce application built with **Python, FastAPI, React and DeepSeek Harness (DSH)**. Shoppers can ask for products, review an order draft and complete checkout themselves. Staff can track stock movements, fulfill orders and inspect partial returns.

Run the full checkout flow with SQLite, a rule-based assistant and simulated payments. No model key is required. The interface and demo commands are in Chinese.

> [!IMPORTANT]
> Run locally with test data. With `STORE_ADMIN_TOKEN` unset, signed-out visitors can access the demo admin panel. Keep the development servers private. The only payment options are local simulation and Stripe test mode.

## Quick start

### Docker Compose

With Docker running and Compose 2.24 or newer, run the following in a fresh checkout. No host Python, Node.js or model key is needed.

```bash
docker compose up --build -d --wait
```

Open the [store](http://127.0.0.1:5173/#chat). Run `docker compose down` to stop it. A named volume keeps your data separate from local development. Set `WEB_PORT` in `.env` to change the host port. [Docker configuration](docs/setup.md#docker-compose)

### Local development

Use Python 3.11+ (3.12 recommended), Node.js 24.9+ and npm.

```bash
git clone https://github.com/Cai123-a/dsh-order-chat.git
cd dsh-order-chat
```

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

### Try an order

![Demo of product search, a draft order, coupon checkout and the SKU graph](docs/demo.gif)

1. Open [AI 导购](http://127.0.0.1:5173/#chat) and paste `帮我下单 2 个无线鼠标` to draft an order for two wireless mice. Stock stays unchanged until submission.
2. Select **去结算**, enter a test address and apply `WELCOME10`. With the original catalog, two mice cost ¥178. The ¥10 discount offsets the ¥10 shipping fee.
3. Submit the order. Under **我的订单**, select **模拟付款** to simulate payment. In the same browser, open **运营后台 → 商城运营 → 订单履约** and enter a test carrier and tracking number.
4. Paste the order number into chat to check shipment details. To see the latest orders, send `查询最近订单`.

![The assistant creates a keyboard and mouse draft for customer review](docs/screenshots/ai-guide.png)

## Architecture

- **Checkout** uses the same [Python order module](backend/src/orders.py) for cart and assistant drafts. A transaction checks the preview version and available stock, saves prices and reduces stock. Unpaid orders expire after 30 minutes and release inventory.
- **Assistant** uses the [DSH Python SDK](backend/src/dsh.py) to start a runtime per turn. Built-in [MCP tools](backend/src/order_tools.py) query the catalog, prepare drafts and look up the shopper’s orders. A Skill supplies reusable instructions. The customer submits the final order.
- **Operations** separates store workflows, technical configuration and staff administration. An independent read-only assistant supports business analysis in DSH mode.
- **Ontology** maps existing records to 12 built-in object types and 11 relationships. Published model versions store configuration. Queries read current business data. Restoring a model leaves transactions intact.

Open the [ontology editor](http://127.0.0.1:5173/#admin/ontology), select **Order** and filter by order number in **对象查询**. Follow `Order → OrderItem → SKU → Inventory` to compare purchased quantities with current stock. See the [model and query code](backend/src/ontology).

![The ontology editor shows SKU links to products, inventory and order items](docs/screenshots/ontology.png)

## Optional configuration

Copy [.env.example](.env.example) to `.env` if you have no existing configuration. Set `CHAT_MODE=dsh` and `DEEPSEEK_API_KEY`, then restart. Use `CHAT_MODE=demo` to force local rules. In DSH mode, conversation and tool data can be sent to the configured model provider.

Manage MCP servers and Skills under **运营后台 → 技术配置**. Only use trusted stdio programs, which run with the backend user’s permissions. The demo supports connection tests. Model-driven tool calls require DSH.

Detailed guides in Chinese cover [MCP and Skills](docs/ai.md), [staff roles, PostgreSQL migration and Stripe testing](docs/setup.md). Back up `backend/data` before upgrading an existing store.

## Verification

Run the following commands with the virtual environment active. The DSH integration suite uses a local model fixture and the real runtime.

```bash
npm test
npm run test:dsh
npm run build
```

[MIT License](LICENSE)
