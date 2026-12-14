import { DatabaseSync } from 'node:sqlite';
import { isAbsolute } from 'node:path';
import { parse } from 'yaml';
import { z } from 'zod';

export const extensionKind = z.enum(['mcp', 'skill']);
export const extensionName = z.string().trim().regex(/^[a-z0-9][a-z0-9_-]{0,31}$/);
export const enabledInput = z.object({ enabled: z.boolean() });
const envKeys = /^[A-Za-z_][A-Za-z0-9_]*$/;
const headerKeys = /^[!#$%&'*+.^_`|~0-9A-Za-z-]+$/;
const value = z.string().max(1024).refine(text => !/[\0\r\n]/.test(text));
const extraFields = keys => z.record(z.string().max(96).regex(keys), value)
  .refine(record => Object.keys(record).length <= 12);
const httpUrl = z.string().trim().max(2048).refine(text => {
  try {
    const url = new URL(text);
    return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password && !url.hash;
  } catch {
    return false;
  }
}, '请输入有效的 HTTP(S) MCP 地址，凭据请通过请求头传入。');

const mcpInput = z.discriminatedUnion('transport', [
  z.object({
    transport: z.literal('streamable-http'),
    url: httpUrl,
    headers: extraFields(headerKeys).default({}),
  }),
  z.object({
    transport: z.literal('stdio'),
    command: value.trim().min(1),
    args: z.array(value).max(24).default([]),
    cwd: value.trim().refine(isAbsolute, '工作目录须为绝对路径。').optional(),
    env: extraFields(envKeys).default({}),
  }),
]);

const installInput = z.discriminatedUnion('kind', [
  z.object({ kind: z.literal('mcp'), name: extensionName, config: mcpInput }),
  z.object({ kind: z.literal('skill'), markdown: z.string().max(48000) }),
]);
const frontmatter = z.object({
  name: z.string().max(32).regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/),
  description: z.string().trim().min(1).max(1024),
  'disable-model-invocation': z.boolean().default(false),
  'user-invocable': z.boolean().default(true),
});

export class ExtensionError extends Error {
  constructor(message, status = 400) {
    super(message);
    this.status = status;
  }
}

export function parseInstallation(input) {
  const parsed = installInput.safeParse(input);
  if (!parsed.success) {
    throw new ExtensionError('扩展配置有误。请检查标识、连接参数或 SKILL.md 的长度。');
  }
  if (parsed.data.kind === 'mcp') return parsed.data;
  const source = parsed.data.markdown.replace(/^\uFEFF/, '').replaceAll('\r\n', '\n');
  const match = /^---[^\S\n]*\n([\s\S]*?)\n---[^\S\n]*\n([\s\S]*)$/.exec(source);
  if (!match?.[2].trim()) throw new ExtensionError('SKILL.md 需要 YAML 元数据和指令正文。');
  let metadata;
  try {
    metadata = frontmatter.parse(parse(match[1], { maxAliasCount: 0 }));
  } catch {
    throw new ExtensionError('请检查 SKILL.md 的 name、description 和可选的调用开关。');
  }
  if (metadata['disable-model-invocation'] && !metadata['user-invocable']) {
    throw new ExtensionError('Skill 至少需要允许自动调用或手动调用中的一种。');
  }
  return {
    kind: 'skill',
    name: metadata.name,
    config: {
      description: metadata.description,
      content: match[2].trim(),
      invocation: {
        modelInvocable: !metadata['disable-model-invocation'],
        userInvocable: metadata['user-invocable'],
      },
    },
  };
}

function fromRow(row) {
  return { kind: row.kind, name: row.name, enabled: Boolean(row.enabled), config: JSON.parse(row.config) };
}

export function extensionSummary({ kind, name, enabled, config }) {
  if (kind === 'skill') return { kind, name, enabled, description: config.description, invocation: config.invocation };
  const endpoint = config.transport === 'stdio' ? null : new URL(config.url);
  return {
    kind, name, enabled, transport: config.transport,
    target: endpoint ? endpoint.origin + endpoint.pathname : config.command,
  };
}

export function openExtensions(filename) {
  const db = new DatabaseSync(filename);
  db.exec(`
    PRAGMA busy_timeout = 5000;
    CREATE TABLE IF NOT EXISTS extensions (
      kind TEXT NOT NULL CHECK (kind IN ('mcp', 'skill')),
      name TEXT NOT NULL,
      enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
      config TEXT NOT NULL,
      PRIMARY KEY (kind, name)
    ) STRICT;
  `);
  const order = ' ORDER BY kind, name';
  const list = db.prepare('SELECT * FROM extensions' + order);
  const active = db.prepare('SELECT * FROM extensions WHERE enabled = 1' + order);
  const find = db.prepare('SELECT * FROM extensions WHERE kind = ? AND name = ?');
  const insert = db.prepare('INSERT INTO extensions(kind, name, config) VALUES (?, ?, ?) ON CONFLICT DO NOTHING RETURNING *');
  const enable = db.prepare('UPDATE extensions SET enabled = ? WHERE kind = ? AND name = ? RETURNING *');
  const remove = db.prepare('DELETE FROM extensions WHERE kind = ? AND name = ?');
  return {
    list: () => list.all().map(fromRow),
    active: () => active.all().map(fromRow),
    get(kind, name) {
      const row = find.get(kind, name);
      return row ? fromRow(row) : null;
    },
    install({ kind, name, config }) {
      const row = insert.get(kind, name, JSON.stringify(config));
      if (!row) throw new ExtensionError('此扩展标识已存在。', 409);
      return fromRow(row);
    },
    setEnabled(kind, name, enabled) {
      const row = enable.get(Number(enabled), kind, name);
      if (!row) throw new ExtensionError('扩展不存在。', 404);
      return fromRow(row);
    },
    remove(kind, name) {
      if (remove.run(kind, name).changes === 0) throw new ExtensionError('扩展不存在。', 404);
    },
    close: () => db.close(),
  };
}

export function readActiveSkills(filename) {
  const db = new DatabaseSync(filename, { readOnly: true });
  try {
    return db.prepare("SELECT * FROM extensions WHERE kind = 'skill' AND enabled = 1 ORDER BY name").all().map(fromRow);
  } finally {
    db.close();
  }
}
