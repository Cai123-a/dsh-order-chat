# 项目路线图

[项目首页](README.md) · [参与开发](CONTRIBUTING.md)

当前版本面向本地单店、单仓场景，已经覆盖导购草稿、交易履约、按件售后、库存流水、权限管理和本体分析。以下是建议的迭代顺序，具体范围及发布时间待定。

## 第一阶段 · 交易可靠性

| 目标 | 验收场景 |
| --- | --- |
| 并发结算回归 | 两位顾客同时购买最后一件商品，只有一笔订单成功，库存流水与订单一致 |
| 跨数据库一致性 | 在 SQLite 和 PostgreSQL 上运行同一组下单、取消、分批退款用例，核对库存和金额 |
| 升级与恢复演练 | 从备份恢复示例店铺，核对订单、收支、本体版本和扩展启用状态 |

## 第二阶段 · 导购与本体分析

| 目标 | 验收场景 |
| --- | --- |
| 导购对话回归集 | 用固定对话覆盖预算筛选、多轮改数量、缺货和跨账号查单，分别记录演示模式与 DSH 的结果 |
| 分析结果可追溯 | 从补货建议查看计算窗口、净销量、可售量和覆盖天数，能手工复算建议值 |
| 模型发布前比较 | 发布前列出对象、字段、关系与规则的差异，提示可能受影响的查询 |

## 第三阶段 · 部署准备

优先验证后台访问控制、外部 MCP 进程隔离、日志脱敏和备份恢复。支付与物流进入真实环境前，再分别验证异常回调、退款对账、运单同步和人工处理流程。

## English summary

Proposed priorities are transaction consistency across databases, reproducible assistant and ontology checks, then deployment safeguards. Live payments and automated shipping remain outside the current demo scope.
