import { randomUUID } from 'node:crypto';
import { dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import express from 'express';
import { z } from 'zod';
import { catalog } from './orders.js';
import { demoReply } from './demo.js';
import { dshReply, DshTimeout } from './dsh.js';
import { extensionRoutes } from './extension-routes.js';

const chatInput = z.object({
  message: z.string().trim().min(1).max(2000),
  history: z.array(z.object({
    role: z.enum(['user', 'assistant']),
    content: z.string().min(1).max(4000),
  })).max(10).default([]),
});
const orderNumber = /^ORD-[A-F0-9]{12}$/i;

export function readConfig(env = process.env) {
  const apiKey = env.DEEPSEEK_API_KEY?.trim();
  const choice = z.enum(['auto', 'dsh', 'demo']).parse(env.CHAT_MODE || 'auto');
  const mode = choice === 'auto' ? (apiKey ? 'dsh' : 'demo') : choice;
  if (mode === 'dsh' && !apiKey) throw new Error('CHAT_MODE=dsh 需要在 .env 配置 DEEPSEEK_API_KEY。');
  const baseURL = env.DEEPSEEK_BASE_URL?.trim();
  if (baseURL) {
    const url = new URL(baseURL);
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) {
      throw new Error('DEEPSEEK_BASE_URL 须使用 HTTP(S) 地址，且不能包含凭据。');
    }
  }
  return {
    mode,
    apiKey,
    baseURL,
    model: env.DSH_MODEL?.trim() || 'deepseek-flash',
    filename: fileURLToPath(new URL('../data/orders.sqlite', import.meta.url)),
    port: z.coerce.number().int().min(1).max(65535).parse(env.API_PORT || '3030'),
    timeoutMs: z.coerce.number().int().min(1000).max(120000).parse(env.DSH_TIMEOUT_MS || '45000'),
  };
}

export function createApp(config, orders, extensions) {
  const app = express();
  let chatInProgress = false;
  app.disable('x-powered-by');
  app.use('/api', (req, res, next) => {
    res.set('Cache-Control', 'no-store');
    const origin = req.get('Origin');
    const host = req.get('Host');
    if (!/^(127\.0\.0\.1|localhost)(:\d+)?$/i.test(host ?? '')
      || (origin && origin !== 'http://' + host && origin !== 'https://' + host)) {
      return res.status(403).json({ error: '此脚手架仅接受本机同源请求。' });
    }
    next();
  });
  app.use('/api', express.json({ limit: '192kb' }));
  if (extensions) app.use('/api/extensions', extensionRoutes(extensions, dirname(config.filename)));

  app.get('/api/health', (_req, res) => res.json({ mode: config.mode, model: config.mode === 'dsh' ? config.model : null }));
  app.get('/api/catalog', (_req, res) => res.json({ items: catalog }));
  app.get('/api/orders', (_req, res) => res.json({ orders: orders.list() }));
  app.get('/api/orders/:orderNo', (req, res) => {
    const order = orderNumber.test(req.params.orderNo) ? orders.get(req.params.orderNo) : null;
    if (!order) return res.status(404).json({ error: '未找到已确认订单。' });
    res.json({ order });
  });

  app.post('/api/chat', async (req, res) => {
    const input = chatInput.safeParse(req.body);
    if (!input.success) return res.status(400).json({ error: '消息须为 1–2000 字，历史消息最多 10 条。' });
    if (chatInProgress) return res.status(429).json({ error: '助手正在处理上一条消息，请稍后重试。' });

    chatInProgress = true;
    const turnId = randomUUID();
    const context = { ...input.data, turnId, config, orders };
    try {
      const response = config.mode === 'dsh'
        ? await dshReply({ ...context, extensions: extensions?.active() ?? [] })
        : { reply: demoReply(context), warnings: [] };
      res.json({ ...response, draft: orders.getDraft(turnId) });
    } catch (error) {
      console.error('[chat]', error.constructor.name, error.code ?? '');
      if (error instanceof DshTimeout) return res.status(504).json({ error: 'DSH 响应超时，请重试。' });
      res.status(502).json({ error: '助手暂时无法回复，请检查服务配置或稍后重试。' });
    } finally {
      chatInProgress = false;
    }
  });

  app.post('/api/drafts/:id/confirm', (req, res) => {
    if (!req.is('application/json')) return res.status(415).json({ error: '请使用 application/json。' });
    const id = z.uuid().safeParse(req.params.id);
    const order = id.success ? orders.confirm(id.data) : null;
    if (!order) return res.status(404).json({ error: '未找到订单草稿。' });
    res.json({ order });
  });

  app.use('/api', (_req, res) => res.status(404).json({ error: '接口不存在。' }));
  app.use('/api', (error, _req, res, _next) => {
    if (error.status === 413) return res.status(413).json({ error: '请求体过大。' });
    if (error.status === 400) return res.status(400).json({ error: '请求格式有误。' });
    console.error('[api]', error.constructor.name, error.code ?? '');
    res.status(500).json({ error: '服务器暂时无法处理请求。' });
  });
  return app;
}
