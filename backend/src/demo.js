import { catalog, OrderError } from './orders.js';

const aliases = {
  'KB-01': '机械键盘|键盘',
  'MS-01': '无线鼠标|鼠标',
  'ST-01': '桌面支架|支架',
  'HD-01': '降噪耳机|耳机',
};
const money = cents => '¥' + (cents / 100).toFixed(2);
const numerals = '零一二三四五六七八九';

function quantityOf(text) {
  if (!text) return 1;
  if (/^\d+$/.test(text)) return Number(text);
  const normalized = text.replaceAll('两', '二');
  if (!normalized.includes('十')) return numerals.indexOf(normalized);
  const [tens, ones] = normalized.split('十');
  return (tens ? numerals.indexOf(tens) : 1) * 10 + (ones ? numerals.indexOf(ones) : 0);
}

export function demoReply({ message, history, turnId, orders }) {
  const orderNo = message.match(/\bORD-[A-F0-9]{12}\b/i)?.[0];
  if (orderNo) {
    const order = orders.get(orderNo);
    if (!order) return '没找到这笔已确认的订单，请核对订单号。';
    const items = order.items.map(item => item.name + ' × ' + item.quantity).join('、');
    return '订单 ' + order.orderNo + ' 已确认。商品：' + items + '，合计 ' + money(order.totalCents) + '。';
  }
  if (/订单/.test(message) && /查询|查看|最近|列出|我的|有哪些|查一下/.test(message)) {
    const recent = orders.list(5);
    if (!recent.length) return '目前还没有已确认的订单。可以先试试「帮我下单 2 个无线鼠标」。';
    return ['最近的订单', ...recent.map(order => order.orderNo + ' · ' + money(order.totalCents) + ' · 已确认')].join('\n');
  }
  if (/目录|商品|多少钱|价格|有什么/.test(message) && !/下单|购买|帮我买|创建订单/.test(message)) {
    return ['当前商品目录', ...catalog.map(item => item.name + '（' + item.sku + '） · ' + money(item.priceCents))].join('\n');
  }
  const previous = history.at(-1);
  const isFollowup = previous?.role === 'assistant' && previous.content.includes('请告诉我商品名称');
  if (/下单|想买|购买|帮我买|来一|创建订单/.test(message) || isFollowup) {
    const number = '([0-9]+|[一二两三四五六七八九十]{1,3})';
    const unit = '[件个把台副套只]?';
    const items = catalog.flatMap(({ sku }) => {
      const name = '(?:' + aliases[sku] + '|' + sku + ')';
      const before = new RegExp(number + '\\s*' + unit + '\\s*' + name, 'i').exec(message);
      const after = new RegExp(name + '\\s*(?:[×x*]\\s*)?' + number + '(?:\\s*' + unit + ')(?!-)', 'i').exec(message);
      if (!before && !after && !new RegExp(name, 'i').test(message)) return [];
      return [{ sku, quantity: quantityOf((before ?? after)?.[1]) }];
    });
    if (!items.length) return '请告诉我商品名称和数量，例如「2 个无线鼠标」。';
    try {
      orders.createDraft(turnId, { items });
      return '订单草稿已生成。请核对商品和金额，点击「确认下单」提交。';
    } catch (error) {
      if (!(error instanceof OrderError)) throw error;
      return error.message;
    }
  }
  if (/确认|提交/.test(message)) return '请在订单草稿卡片中点击「确认下单」，系统会显示正式订单号。';
  return '我可以帮你查看商品目录、准备订单或查询已确认的订单。试试「查看商品目录」或「查询最近订单」。';
}
