import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { DeepSeekHarness } from '@deepseek-ai/dsh-sdk-client';
import { ExtensionError } from './extensions.js';
import { resolveMcp } from './mcp.js';

const patchSource = new URL('./order-tools.patch.yml', import.meta.url);
const plugin = fileURLToPath(new URL('./order-tools.js', import.meta.url));
const skillProvider = fileURLToPath(new URL('./installed-skills.js', import.meta.url));
const systemVariables = [
  process.platform === 'win32' ? 'Path' : 'PATH',
  'SystemRoot', 'WINDIR', 'HOME', 'USERPROFILE', 'TMP', 'TEMP', 'TMPDIR', 'LANG',
];

export class DshTimeout extends Error {}

export async function dshReply({ message, history, turnId, config, extensions = [] }) {
  const dshHome = join(dirname(config.filename), 'dsh');
  await mkdir(dshHome, { recursive: true });
  // Cordis resolves external plugins by their literal absolute module path.
  const patch = join(dshHome, 'orders.patch.yml');
  const overlay = await readFile(patchSource, 'utf8');
  const env = Object.fromEntries(systemVariables.flatMap(name => (
    process.env[name] === undefined ? [] : [[name, process.env[name]]]
  )));
  env.DEEPSEEK_API_KEY = config.apiKey;
  if (config.baseURL) env.DEEPSEEK_BASE_URL = config.baseURL;
  env.ORDER_CHAT_DB = config.filename;

  const enabledSkills = extensions.filter(extension => extension.kind === 'skill');
  const rows = [{ id: 'order-tools', name: plugin }];
  if (enabledSkills.length) rows.push(
    { id: 'managed-skills', name: '@deepseek-ai/dsh-skill' },
    { id: 'managed-skill-provider', name: skillProvider },
    { id: 'managed-skill-tool', name: '@deepseek-ai/dsh-tool-skill' },
  );
  const warnings = [];
  let mcpRows = '';
  for (const extension of extensions.filter(entry => entry.kind === 'mcp')) {
    const variable = 'DSH_ORDER_MCP_' + Object.keys(env).length;
    try {
      const serialized = JSON.stringify(resolveMcp(extension, dirname(config.filename)));
      if (serialized.length > 24000) throw new ExtensionError('展开后的连接配置过长。');
      env[variable] = serialized;
      mcpRows += '    - id: extension-mcp-' + extension.name + '\n'
        + "      name: '@deepseek-ai/dsh-mcp-client'\n"
        + '      config: !!js JSON.parse(process.env.' + variable + ')\n';
    } catch (error) {
      if (!(error instanceof ExtensionError)) throw error;
      warnings.push(extension.name + ' · ' + error.message);
    }
  }
  const builtinRows = rows.map(row => '    - ' + JSON.stringify(row) + '\n').join('');
  await writeFile(patch, overlay + '\n- insert:\n' + builtinRows + mcpRows);

  const slash = /^\/([a-z0-9-]+)(?:\s+([\s\S]*))?$/.exec(message);
  const selectedSkill = slash && enabledSkills.find(skill => skill.name === slash[1] && skill.config.invocation.userInvocable);
  const input = selectedSkill
    ? '/' + selectedSkill.name + ' ' + JSON.stringify({ history, message: slash[2] || '请执行此 Skill。' })
    : JSON.stringify({ history, message });

  const harness = new DeepSeekHarness({
    profile: 'sdk-minimal',
    patches: [patch],
    dshHome,
    cwd: dshHome,
    processCwd: dshHome,
    env,
    model: config.model,
    reasoningEffort: 'off',
    maxTokens: 2048,
    initializeTimeoutMs: Math.min(config.timeoutMs, 15000),
    requestTimeoutMs: config.timeoutMs,
  });

  let timer;
  try {
    const result = await Promise.race([
      harness.run(input, { sessionId: turnId }),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new DshTimeout('DSH 响应超时')), config.timeoutMs);
      }),
    ]);
    if (['error', 'aborted'].includes(result.finishReason) || !result.finalResponse.trim()) {
      throw new Error('DSH turn failed (' + result.finishReason + ')');
    }
    return { reply: result.finalResponse.trim(), warnings };
  } finally {
    clearTimeout(timer);
    await harness.close();
  }
}
