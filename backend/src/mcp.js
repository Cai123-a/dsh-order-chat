import { Context } from '@deepseek-ai/cordis';
import { probeServer } from '@deepseek-ai/dsh-mcp-client';
import { ExtensionError } from './extensions.js';

const allowedEnv = /\$\{([A-Za-z_][A-Za-z0-9_]*)\}/g;

export function resolveMcp({ name, config }, cwd) {
  function resolveFields(fields) {
    return Object.fromEntries(Object.entries(fields).map(([key, template]) => [
      key,
      template.replace(allowedEnv, (_match, variable) => {
        const secret = process.env[variable];
        if (secret === undefined) throw new ExtensionError('缺少后端环境变量 ' + variable + '。', 422);
        if (secret.length > 2048 || /[\0\r\n]/.test(secret)) {
          throw new ExtensionError('后端环境变量 ' + variable + ' 无法用于 MCP 配置。', 422);
        }
        return secret;
      }),
    ]));
  }
  const transport = config.transport === 'stdio'
    ? { ...config, cwd: config.cwd ?? cwd, env: resolveFields(config.env) }
    : { ...config, headers: resolveFields(config.headers) };
  return {
    ...transport,
    serverName: name,
    expandTemplates: false,
    startupTimeoutMs: 6000,
    closeTimeoutMs: 2500,
    toolCallTimeoutMs: 30000,
    failOnStartupError: false,
    reconnect: { enabled: false },
  };
}

export async function testMcp(extension, cwd) {
  const result = await probeServer(new Context(), resolveMcp(extension, cwd), {
    timeoutMs: 8000,
    maxToolNames: 50,
  });
  if (!result.closeConfirmed || result.cleanupError) {
    throw new ExtensionError('MCP 测试连接未能正常关闭。', 502);
  }
  if (!result.ok) {
    throw new ExtensionError(result.stage === 'list' ? '已连接，但读取工具列表失败。' : '无法连接到 MCP 服务，请检查连接参数。', 502);
  }
  return { tools: result.toolNames, truncated: result.truncated };
}
