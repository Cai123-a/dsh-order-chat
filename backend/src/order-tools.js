import { defineTool } from '@deepseek-ai/dsh-tools';
import { catalog, openOrders, OrderError } from './orders.js';

export const name = 'order-chat-tools';
export const inject = ['tools'];

export function apply(ctx) {
  const orders = openOrders(process.env.ORDER_CHAT_DB);
  ctx.on('dispose', () => orders.close());
  const output = {
    schema: { type: 'string' },
    render: (_args, value) => [{ type: 'text', text: value }],
  };

  ctx.tools.register(defineTool({
    name: 'list_products',
    description: '列出商品 SKU、名称及价格。金额单位为人民币分。',
    parameters: {},
    output,
    async execute() {
      return JSON.stringify(catalog);
    },
  }));

  ctx.tools.register(defineTool({
    name: 'create_order_draft',
    description: '为明确提出下单需求的用户准备订单。前端人工确认后才会生成正式订单。',
    parameters: {
      items: {
        type: 'array',
        required: true,
        items: {
          type: 'object',
          additionalProperties: false,
          properties: {
            sku: { type: 'string', required: true, description: '目录中的商品 SKU。' },
            quantity: { type: 'number', required: true, description: '数量，1 到 99 的整数。' },
          },
        },
      },
    },
    output,
    async execute({ items }, exec) {
      exec.signal.throwIfAborted();
      if (!exec.agent) throw new Error('订单草稿必须关联对话会话。');
      try {
        const draft = orders.createDraft(exec.agent.id, { items });
        return JSON.stringify({ status: draft.status, items: draft.items, totalCents: draft.totalCents });
      } catch (error) {
        if (!(error instanceof OrderError)) throw error;
        return JSON.stringify({ error: error.message });
      }
    },
  }));

  ctx.tools.register(defineTool({
    name: 'get_order',
    description: '用完整订单号查询一笔已确认订单。',
    parameters: { orderNo: { type: 'string', required: true } },
    output,
    async execute({ orderNo }) {
      return JSON.stringify(orders.get(orderNo));
    },
  }));

  ctx.tools.register(defineTool({
    name: 'list_orders',
    description: '按确认时间倒序列出最近 5 笔订单。',
    parameters: {},
    output,
    async execute() {
      return JSON.stringify(orders.list(5));
    },
  }));
}
