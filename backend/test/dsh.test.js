import assert from 'node:assert/strict';
import { once } from 'node:events';
import { mkdtempDisposable, realpath } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import { createApp, readConfig } from '../src/app.js';
import { openExtensions } from '../src/extensions.js';
import { openOrders } from '../src/orders.js';
import { fixtureResult, mcpHttp } from './mcp-fixture.js';

function sendTurn(res, block, model) {
  const tool = block.type === 'tool_use';
  const usage = { input_tokens: 40, output_tokens: 15 };
  const events = [
    { type: 'message_start', message: { id: 'msg_test', type: 'message', role: 'assistant', model, content: [], stop_reason: null, stop_sequence: null, usage } },
    { type: 'content_block_start', index: 0, content_block: tool ? { ...block, input: {} } : { type: 'text', text: '' } },
    { type: 'content_block_delta', index: 0, delta: tool
      ? { type: 'input_json_delta', partial_json: JSON.stringify(block.input) }
      : { type: 'text_delta', text: block.text } },
    { type: 'content_block_stop', index: 0 },
    { type: 'message_delta', delta: { stop_reason: tool ? 'tool_use' : 'end_turn', stop_sequence: null }, usage },
    { type: 'message_stop' },
  ];
  res.writeHead(200, { 'Content-Type': 'text/event-stream' });
  res.end(events.map(event => 'event: ' + event.type + '\ndata: ' + JSON.stringify(event) + '\n\n').join(''));
}

test('真实 DSH 运行时编排订单工具、MCP 服务和 Skill', { timeout: 90000 }, async t => {
  const root = await realpath(tmpdir());
  const temp = await mkdtempDisposable(join(root, 'dsh-order-test-'));
  assert.equal(dirname(await realpath(temp.path)), root);
  let server;
  let orders;
  let extensions;
  let mock;
  t.after(async () => {
    await Promise.all([server, mock].filter(Boolean).map(httpServer => new Promise(resolve => httpServer.close(resolve))));
    extensions?.close();
    orders?.close();
    await temp.remove();
  });
  const requests = [];
  let savedNo;
  let exercise;
  const skillInstruction = 'Process the inventory with the installed MCP.';
  mock = createServer(async (req, res) => {
    if (req.url === '/mcp') return mcpHttp(req, res);
    if (req.url !== '/v1/messages') {
      res.writeHead(404).end();
      return;
    }
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    const body = JSON.parse(Buffer.concat(chunks).toString());
    requests.push(body);
    const blocks = body.messages.flatMap(message => message.content);
    const toolResult = blocks.find(block => block.type === 'tool_result');
    if (exercise === 'manual') {
      return sendTurn(res, { type: 'text', text: '已手动加载。' }, body.model);
    }
    if (exercise === 'extensions') {
      const results = blocks.filter(block => block.type === 'tool_result');
      const tool = [
        { name: 'skill', input: { name: 'inventory-guide' } },
        { name: 'mcp__inventory__lookup', input: {} },
        { name: 'mcp__local_stock__lookup', input: {} },
      ][results.length];
      if (!tool) return sendTurn(res, { type: 'text', text: fixtureResult }, body.model);
      return sendTurn(res, { type: 'tool_use', id: 'step_' + tool.name, ...tool }, body.model);
    }
    if (toolResult) {
      const text = savedNo ? '已查询订单 ' + savedNo : '草稿已生成，请确认下单。';
      sendTurn(res, { type: 'text', text }, body.model);
    } else {
      const name = savedNo ? 'get_order' : 'create_order_draft';
      const input = savedNo ? { orderNo: savedNo } : { items: [{ sku: 'MS-01', quantity: 2 }] };
      sendTurn(res, { type: 'tool_use', id: 'toolu_1', name, input }, body.model);
    }
  }).listen(0, '127.0.0.1');
  await once(mock, 'listening');

  const config = {
    ...readConfig({
      CHAT_MODE: 'dsh',
      DEEPSEEK_API_KEY: 'test-local-fixture',
      DEEPSEEK_BASE_URL: 'http://127.0.0.1:' + mock.address().port,
    }),
    filename: join(temp.path, 'orders.sqlite'),
  };
  orders = openOrders(config.filename);
  extensions = openExtensions(config.filename);
  server = createApp(config, orders, extensions).listen(0, '127.0.0.1');
  await once(server, 'listening');
  const base = 'http://127.0.0.1:' + server.address().port + '/api';
  const post = (path, body) => fetch(base + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });

  const response = await post('/chat', { message: '帮我下单 2 个无线鼠标' });
  const data = await response.json();
  assert.equal(response.status, 200, JSON.stringify(data));
  assert.deepEqual(requests[0].tools.map(tool => tool.name).sort(), [
    'create_order_draft', 'get_order', 'list_orders', 'list_products',
  ]);
  assert.equal(data.draft?.totalCents, 17800, JSON.stringify(requests.at(-1).messages.at(-1).content));
  assert.deepEqual(orders.list(), []);
  const { order } = await (await post('/drafts/' + data.draft.id + '/confirm', {})).json();
  savedNo = order.orderNo;
  const query = await (await post('/chat', { message: '查一下 ' + savedNo })).json();
  assert.match(query.reply, new RegExp(savedNo));
  assert.equal(query.draft, null);
  const toolResults = requests.flatMap(request => request.messages.flatMap(message =>
    Array.isArray(message.content) ? message.content.filter(block => block.type === 'tool_result') : []));
  assert.equal(toolResults.length, 2);
  assert.match(JSON.stringify(toolResults[1]), /确认|confirmed/);
  assert.match(JSON.stringify(toolResults[1]), new RegExp(savedNo));

  const mcp = await post('/extensions', {
    kind: 'mcp', name: 'inventory', config: {
      transport: 'streamable-http', url: 'http://127.0.0.1:' + mock.address().port + '/mcp',
    },
  });
  const local = await post('/extensions', {
    kind: 'mcp', name: 'local_stock', config: {
      transport: 'stdio', command: process.execPath,
      args: [fileURLToPath(new URL('./mcp-fixture.js', import.meta.url))],
    },
  });
  const skill = await post('/extensions', {
    kind: 'skill', markdown: '---\nname: inventory-guide\ndescription: Check stock before drafting\n---\n\n' + skillInstruction,
  });
  assert.equal(mcp.status, 201);
  assert.equal(local.status, 201);
  assert.equal(skill.status, 201);
  for (const path of ['/mcp/inventory', '/mcp/local_stock', '/skill/inventory-guide']) {
    const enabled = await fetch(base + '/extensions' + path, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: '{"enabled":true}',
    });
    assert.equal(enabled.status, 200);
  }

  exercise = 'extensions';
  const firstExtensionRequest = requests.length;
  const extended = await post('/chat', { message: '用 inventory-guide 查库存' });
  const extendedData = await extended.json();
  assert.equal(extended.status, 200, JSON.stringify(extendedData));
  assert.deepEqual(extendedData.warnings, []);
  assert.equal(extendedData.reply, fixtureResult);
  const advertised = requests[firstExtensionRequest].tools.map(tool => tool.name);
  assert.ok(advertised.includes('skill'));
  assert.ok(advertised.includes('mcp__inventory__lookup'));
  assert.ok(advertised.includes('mcp__local_stock__lookup'));
  assert.match(JSON.stringify(requests.at(-1).messages), /Process the inventory with the installed MCP/);
  const mcpResults = requests.at(-1).messages.flatMap(message => message.content).filter(block =>
    block.type === 'tool_result' && JSON.stringify(block).includes(fixtureResult));
  assert.equal(mcpResults.length, 2);

  exercise = 'manual';
  const manual = await post('/chat', { message: '/inventory-guide 告诉我怎么查库存' });
  assert.equal(manual.status, 200, await manual.text());
  assert.match(JSON.stringify(requests.at(-1).messages), /<skill_content name=\\"inventory-guide\\"/);

  extensions.setEnabled('mcp', 'inventory', false);
  extensions.remove('mcp', 'local_stock');
  extensions.setEnabled('skill', 'inventory-guide', false);
  const disabled = await post('/chat', { message: '检查扩展停用状态' });
  assert.equal(disabled.status, 200);
  assert.deepEqual(requests.at(-1).tools.map(tool => tool.name).sort(), [
    'create_order_draft', 'get_order', 'list_orders', 'list_products',
  ]);
});
