import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import { createApp, readConfig } from '../src/app.js';
import { openExtensions } from '../src/extensions.js';
import { openOrders } from '../src/orders.js';
import { mcpHttp } from './mcp-fixture.js';

test('扩展管理接口验证配置，测试两种 MCP 传输，并持久化启停与卸载', { timeout: 45000 }, async t => {
  const orders = openOrders(':memory:');
  const extensions = openExtensions(':memory:');
  const fixture = createServer(mcpHttp).listen(0, '127.0.0.1');
  const api = createApp(readConfig({ CHAT_MODE: 'demo' }), orders, extensions).listen(0, '127.0.0.1');
  t.after(async () => {
    await Promise.all([fixture, api].map(server => new Promise(resolve => server.close(resolve))));
    extensions.close();
    orders.close();
  });
  await Promise.all([once(fixture, 'listening'), once(api, 'listening')]);
  const base = 'http://127.0.0.1:' + api.address().port + '/api/extensions';
  const request = (path, method, body, headers = {}) => fetch(base + path, {
    method, headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body),
  });

  const markdown = '---\nname: summary\ndescription: Summarize orders\n---\n\nUse a table.';
  assert.equal((await request('', 'POST', { kind: 'skill', markdown: '# Invalid' })).status, 400);
  assert.equal((await request('', 'POST', { kind: 'skill', markdown }, { Origin: 'https://example.com' })).status, 403);
  const skill = await request('', 'POST', { kind: 'skill', markdown });
  assert.equal(skill.status, 201);
  assert.equal((await skill.json()).extension.enabled, false);
  assert.equal((await request('', 'POST', { kind: 'skill', markdown })).status, 409);
  assert.equal((await request('/skill/summary', 'PATCH', { enabled: true })).status, 200);
  assert.equal(extensions.active()[0].config.content, 'Use a table.');
  assert.equal((await request('/skill/summary', 'DELETE')).status, 204);

  const configurations = [
    { transport: 'streamable-http', url: 'http://127.0.0.1:' + fixture.address().port + '/mcp',
      headers: { 'X-Fixture': 'fixture-value' } },
    { transport: 'stdio', command: process.execPath, args: [fileURLToPath(new URL('./mcp-fixture.js', import.meta.url))] },
  ];
  for (const config of configurations) {
    const name = config.transport === 'stdio' ? 'inventory-local' : 'inventory-http';
    const path = '/mcp/' + name;
    assert.equal((await request('', 'POST', { kind: 'mcp', name, config })).status, 201);
    const probe = await request(path + '/test', 'POST', {});
    const result = await probe.json();
    assert.equal(probe.status, 200, JSON.stringify(result));
    assert.deepEqual(result.tools, ['lookup']);
    assert.equal((await request(path, 'PATCH', { enabled: true })).status, 200);
    assert.equal((await request(path, 'PATCH', { enabled: false })).status, 200);
  }
  const saved = await (await fetch(base)).text();
  assert.match(saved, /inventory-http/);
  assert.doesNotMatch(saved, /fixture-value|mcp-fixture\.js/);
  assert.deepEqual(extensions.active(), []);
});
