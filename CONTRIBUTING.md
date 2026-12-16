# 参与开发

[中文首页](README.md) · [English setup](README.en.md#quick-start) · [路线图](ROADMAP.md)

先按[本地开发](docs/development.md#本地开发)准备依赖并运行演示模式。没有写权限的贡献者可以 Fork 仓库，在自己的分支上提交修改，再向原仓库的 `main` 发起 Pull Request。

## 提交问题

通过 [Issue 模板](https://github.com/Cai123-a/dsh-order-chat/issues/new/choose) 报告故障或建议新功能。漏洞详情请按 [安全说明](SECURITY.md) 私下报告。

## 从哪里改起

| 改动 | 代码入口 | 验证重点 |
| --- | --- | --- |
| 结算和优惠 | [订单模块](backend/src/orders.py) | 满减和包邮临界值、预览后改价、重复提交 |
| 售后与库存 | [售后处理](backend/src/after_sales.py) | 分批退货、尾差、可售数量、重复验收 |
| 导购工具 | [工具实现](backend/src/order_tools.py) 和 [DSH 编排](backend/src/dsh.py) | 游客和登录用户隔离、草稿等待确认、工具调用失败 |
| 本体与报表 | [后端模型](backend/src/ontology) 和 [图谱界面](frontend/src/ontology.jsx) | 关联方向、对象去重、权限、历史版本兼容 |
| 后台导航 | [后台入口](frontend/src/admin.jsx) | 菜单分组、直接访问链接、不同员工角色的可见范围 |

## 提交前验证

在仓库根目录激活虚拟环境后，按改动范围运行检查。[CI](.github/workflows/ci.yml) 在 Ubuntu 和 Windows 上执行以下三项。

```bash
npm test
npm run test:dsh
npm run build
```

- `npm test` 覆盖商城业务、售后与升级流程。
- `npm run test:dsh` 用本地模拟模型驱动真实 DSH 运行时，无需个人 API Key。
- `npm run build` 验证前端能否构建。涉及界面时，另用浏览器检查交互和窄屏布局。
- 仅修改文档时，检查相对链接、截图和示例命令。改动数据库结构时，请补充旧数据升级用例。

## 描述改动

在 PR 中写明用户遇到的问题、复现步骤、修改后的预期结果，以及执行过的检查。涉及订单金额或库存时，附上修改前后的具体数字。涉及界面时，可以附脱敏截图。

请勿提交 `.env`、密钥、真实收货信息、数据库或 DSH 会话日志。提交前用 `git status --short` 和 `git diff --cached` 核对文件及内容。

## English summary

Fork the repository, work on a branch and open a pull request against `main`. Include reproduction steps, expected behavior and the checks you ran. Use synthetic data, remove credentials and attach redacted screenshots for UI changes. See [verification](README.en.md#verification) for the test commands.
