# 本地开发与二次开发

[项目首页](../README.md) · [文档中心](../README.md#文档中心)

## 本地开发

后端使用 **Python 3.11+**，推荐 Python 3.12。前端使用 **Node.js 24.9+** 和 npm。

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

## 代码结构与验证

| 路径 | 用途 |
| --- | --- |
| [`storefront.jsx`](../frontend/src/storefront.jsx)、[`admin.jsx`](../frontend/src/admin.jsx) | 商城、结算、我的订单与运营后台 |
| [`app.py`](../backend/src/app.py)、[`settings.py`](../backend/src/settings.py) | FastAPI 请求处理与环境配置 |
| [`catalog.py`](../backend/src/catalog.py)、[`cart.py`](../backend/src/cart.py)、[`orders.py`](../backend/src/orders.py) | 商品库存、购物车、结算与订单状态 |
| [`after_sales.py`](../backend/src/after_sales.py)、[`operations.jsx`](../frontend/src/operations.jsx) | 售后审核与验收、运营库存流水和售后界面 |
| [`dsh.py`](../backend/src/dsh.py)、[`order-tools.patch.yml`](../backend/src/order-tools.patch.yml) | Python SDK 对话编排、扩展装配与订单助手提示词 |
| [`order_tools.py`](../backend/src/order_tools.py) | Python MCP 服务和内置订单工具 |
| [`extensions.py`](../backend/src/extensions.py)、[`mcp.py`](../backend/src/mcp.py) | 扩展配置校验、持久化及 MCP 连接测试 |
| [`accounts.py`](../backend/src/accounts.py)、[`management.jsx`](../frontend/src/management.jsx) | 会话、角色、客服工单和经营看板 |
| [`payments.py`](../backend/src/payments.py)、[`migrations.py`](../backend/src/migrations.py) | 支付渠道、异步退款、超时释放和表结构升级 |
| [`ontology`](../backend/src/ontology)、[`ontology.jsx`](../frontend/src/ontology.jsx) | 模型、对象遍历、分析报表与图谱编辑 |
| [`demo.py`](../backend/src/demo.py) | 无密钥演示 |

```bash
npm test          # 商城、库存、售后和扩展管理
npm run test:dsh  # 本地模拟模型驱动真实 DSH，验证订单、MCP 与 Skill
npm run build     # 生成 frontend/dist
npm start         # 本机预览构建后的前端和 API
```

## 接入自己的业务

1. **替换商品**。在「商城运营 → 商品与库存」创建 SKU 并配置库存。演示模式的商品别名在 [demo.py](../backend/src/demo.py) 中，新增商品后同步检查中文下单表达。
2. **接入库存查询**。优先用内置的 [MCP 示例](../backend/test/mcp_fixture.py) 验证连接，再换成业务服务。先用只读工具验证权限和返回值。参阅 [安装 MCP](ai.md#安装-mcp)。
3. **定义回复格式**。导入 [订单摘要 Skill](ai.md#导入-skill)。用有订单和无订单的账号分别体验，检查能否区分未查询到记录和工具执行失败。
4. **扩展数据关联**。先在 [本体中心](ontology.md) 使用现有来源定义对象，再考虑增加后端来源。新增关联需要验证对象标识、访问权限和旧版本兼容性。

提交前参考 [贡献指南](../CONTRIBUTING.md) 选择测试，并在 PR 中记录结果。
