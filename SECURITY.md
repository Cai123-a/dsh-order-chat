# 安全说明 · Security policy

## 报告安全问题

请勿在公开 Issue、PR、截图或示例代码中披露漏洞细节、利用步骤、密钥、会话标识、订单或个人信息。

- 如果 [Security](https://github.com/Cai123-a/dsh-order-chat/security) 页面提供 **Report a vulnerability**，请通过该入口私下提交。
- 若入口不可用，请仅在 [Issues](https://github.com/Cai123-a/dsh-order-chat/issues/new) 请求维护者提供私密联系方式。标题可用「请求安全报告渠道」，正文仅写「请提供私密联系渠道」。获得私密渠道后再发送详情。
- 私下报告时请注明版本或提交号、运行环境、影响范围及使用虚构数据的最小复现。不要附真实数据库、凭据或未脱敏日志。

## 本地运行边界

当前版本用于本地演示与开发。报告前请确认最新版本或主分支是否仍有相同行为。项目尚未承诺维护多个历史版本。

- 默认仅绑定本机。未设置 `STORE_ADMIN_TOKEN` 时，未登录访客可以访问演示后台。在共享环境中请限制访问并配置管理员身份验证。
- 保持 `.env`、数据库、备份和会话日志私有。使用模型时，对话和工具结果可能发送至模型服务。
- 测试 stdio MCP 时就会启动本地程序。仅安装可信服务与 Skill，限制使用范围，按需授权。外部服务应自行校验访问权限。
- 支付仅限模拟和 Stripe 测试模式，使用虚构订单和地址。见[配置指南](docs/setup.md)。

## Reporting in English

Do not publish sensitive details. Use **Report a vulnerability** on the [Security page](https://github.com/Cai123-a/dsh-order-chat/security) when available. Otherwise, open a blank issue requesting a private channel without disclosing any details. Share the affected version, environment, impact and sanitized reproduction privately. This is a local demo with a privileged guest mode when no admin token is set.
