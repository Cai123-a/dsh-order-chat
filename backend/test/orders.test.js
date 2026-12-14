import assert from 'node:assert/strict';
import { once } from 'node:events';
import { randomUUID } from 'node:crypto';
import test from 'node:test';
import { createApp, readConfig } from '../src/app.js';
import { openOrders, OrderError } from '../src/orders.js';

test('价格由目录计算，草稿不出现在订单列表，重复确认保持同一记录', () => {
  using orders = disposableOrders();
  const id = randomUUID();
  assert.throws(() => orders.createDraft(id, { items: [{ sku: 'MISSING', quantity: 1 }] }), OrderError);
  assert.throws(() => orders.createDraft(id, { items: [{ sku: 'MS-01', quantity: 0 }] }), OrderError);
  const draft = orders.createDraft(id, { items: [
    { sku: 'MS-01', quantity: 1, priceCents: 1 },
    { sku: 'MS-01', quantity: 2 },
  ] });
  assert.equal(draft.items[0].quantity, 3);
  assert.equal(draft.totalCents, 26700);
  assert.equal(orders.get(draft.orderNo), null);
  assert.deepEqual(orders.list(), []);
  const order = orders.confirm(id);
  assert.equal(order.status, 'confirmed');
  assert.deepEqual(orders.confirm(id), order);
  assert.deepEqual(orders.get(draft.orderNo), order);
  assert.deepEqual(orders.list(), [order]);
});

test('演示模式通过 HTTP 创建草稿、确认、查询及拦截跨源提交', async t => {
  using orders = disposableOrders();
  const server = createApp(readConfig({ CHAT_MODE: 'demo' }), orders).listen(0, '127.0.0.1');
  t.after(() => server.close());
  await once(server, 'listening');
  const url = 'http://127.0.0.1:' + server.address().port + '/api';
  const post = (path, body, headers = {}) => fetch(url + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body),
  });
  assert.equal((await post('/chat', { message: '' })).status, 400);
  const response = await post('/chat', { message: '帮我下单 2 个无线鼠标和三把机械键盘' });
  assert.equal(response.status, 200);
  const { draft } = await response.json();
  assert.equal(draft.status, 'draft');
  assert.equal(draft.totalCents, 107500);
  assert.equal((await fetch(url + '/orders/' + draft.orderNo)).status, 404);
  const path = '/drafts/' + draft.id + '/confirm';
  assert.equal((await post(path, {}, { Origin: 'https://example.com' })).status, 403);
  const { order } = await (await post(path, {})).json();
  assert.equal(order.status, 'confirmed');
  assert.deepEqual(await (await fetch(url + '/orders/' + order.orderNo)).json(), { order });
  assert.match((await (await post('/chat', { message: '查询最近订单' })).json()).reply, new RegExp(order.orderNo));
});

function disposableOrders() {
  const orders = openOrders(':memory:');
  return { ...orders, [Symbol.dispose]: orders.close };
}
