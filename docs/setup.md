# 配置与运维指南

[返回首页](../README.md) · [快速启动](../README.md#快速开始) · [源码开发](development.md) · [管理权限](#运营与权限) · [数据库迁移](#数据库升级) · [支付演练](#支付演练)

首次体验可直接使用 SQLite 和模拟支付。需要调整配置时，在仓库根目录从 [环境变量示例](../.env.example) 创建 `.env`，已有文件请直接编辑。修改后重启前后端。请勿提交密钥、数据库和对话日志。

| 目标 | 配置 | 如何确认 |
| --- | --- | --- |
| 限制后台访问 | 设置 `STORE_ADMIN_TOKEN` | 在新的无痕窗口访问后台，确认需要验证身份 |
| 切换数据库 | 设置 `STORE_POSTGRES_DSN` 和管理口令 | 迁移已有数据时先核对行数和金额，再启动服务 |
| 测试支付渠道 | 配置下文的 Stripe 测试密钥与事件转发 | 核对订单状态与经营看板的收支流水 |

## Docker Compose

使用支持 Linux 容器的 Docker 和 Compose 2.24+。首次构建需要访问镜像仓库、npm 和 PyPI。在项目根目录执行以下命令。

```bash
docker compose up --build -d --wait
docker compose ps
docker compose logs --tail 60 store
```

镜像使用 Node 构建 React 页面，由非 root 用户运行 Python 服务。前端与 API 共用 [本机入口](http://127.0.0.1:5173)，健康检查会查询订单表。开发模式仍可单独启动前后端。

| 现象或需求 | 处理方式 |
| --- | --- |
| 端口占用 | 在根目录 `.env` 设置 `WEB_PORT=3175`，重新执行启动命令后访问 `http://127.0.0.1:3175`。容器内部端口固定为 3030 |
| 停止和更新 | `docker compose down` 保留命名卷。更新代码后再次构建启动。`down -v` 会删除卷内数据，请避免误用 |
| 看不到本地历史订单 | 默认命名卷 `store-data` 挂载在 `/app/backend/data`，与宿主机开发数据库独立。升级前请停服并备份该卷 |
| 启用 DSH 或管理口令 | 编辑根目录 `.env` 后重新执行 `docker compose up -d --force-recreate --wait`。仅在该文件中保存商城需要的配置 |
| 连接外部服务 | 容器内 `127.0.0.1` 指容器本身。数据库和 MCP 需填写容器可达地址。stdio 依赖需装在镜像内，可用 `/usr/local/bin/python` 和参数 `/app/backend/test/mcp_fixture.py` 测试 |
| Stripe 测试 | 将下文 CLI 的转发端口从 3030 改为映射的 `WEB_PORT`，默认 5173 |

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
