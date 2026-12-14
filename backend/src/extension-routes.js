import { Router } from 'express';
import { enabledInput, extensionKind, extensionName, extensionSummary, ExtensionError, parseInstallation } from './extensions.js';
import { resolveMcp, testMcp } from './mcp.js';

export function extensionRoutes(registry, cwd) {
  const router = Router();
  let probing = false;

  router.use((req, res, next) => {
    if (['POST', 'PATCH'].includes(req.method) && !req.is('application/json')) {
      return res.status(415).json({ error: '请使用 application/json。' });
    }
    next();
  });

  router.get('/', (_req, res) => res.json({ extensions: registry.list().map(extensionSummary) }));
  router.post('/', (req, res) => {
    const extension = registry.install(parseInstallation(req.body));
    res.status(201).json({ extension: extensionSummary(extension) });
  });

  router.use('/:kind/:name', (req, res, next) => {
    const kind = extensionKind.safeParse(req.params.kind);
    const name = extensionName.safeParse(req.params.name);
    const entry = kind.success && name.success ? registry.get(kind.data, name.data) : null;
    if (!entry) return res.status(404).json({ error: '扩展不存在。' });
    res.locals.extension = entry;
    next();
  });

  router.patch('/:kind/:name', (req, res) => {
    const input = enabledInput.safeParse(req.body);
    if (!input.success) throw new ExtensionError('请提供扩展的启用状态。');
    const entry = res.locals.extension;
    if (input.data.enabled && entry.kind === 'mcp') resolveMcp(entry, cwd);
    res.json({ extension: extensionSummary(registry.setEnabled(entry.kind, entry.name, input.data.enabled)) });
  });
  router.delete('/:kind/:name', (_req, res) => {
    const { kind, name } = res.locals.extension;
    registry.remove(kind, name);
    res.status(204).end();
  });
  router.post('/mcp/:name/test', async (_req, res) => {
    if (probing) throw new ExtensionError('正在测试另一条连接。', 429);
    probing = true;
    try {
      res.json(await testMcp(res.locals.extension, cwd));
    } finally {
      probing = false;
    }
  });
  router.use((error, _req, res, next) => {
    if (!(error instanceof ExtensionError)) return next(error);
    res.status(error.status).json({ error: error.message });
  });
  return router;
}
