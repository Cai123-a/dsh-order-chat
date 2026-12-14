import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';

export const tool = {
  name: 'lookup',
  description: 'Return the sample inventory count.',
  inputSchema: { type: 'object', properties: {} },
};
export const fixtureResult = 'available: 42';

export function mcpReply({ id, method, params }) {
  if (id === undefined) return null;
  const message = { jsonrpc: '2.0', id };
  switch (method) {
    case 'initialize':
      return { ...message, result: {
        protocolVersion: params.protocolVersion,
        serverInfo: { name: 'inventory-fixture', version: '1.0.0' },
        capabilities: { tools: {} },
      } };
    case 'tools/list':
      return { ...message, result: { tools: [tool] } };
    case 'tools/call':
      return { ...message, result: { content: [{ type: 'text', text: fixtureResult }] } };
    default:
      return { ...message, error: { code: -32601, message: 'Method not found' } };
  }
}

export async function mcpHttp(req, res) {
  if (req.method !== 'POST') return res.writeHead(405).end();
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const reply = mcpReply(JSON.parse(Buffer.concat(chunks).toString()));
  if (!reply) return res.writeHead(202).end();
  res.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(reply));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const lines = createInterface({ input: process.stdin });
  for await (const line of lines) {
    const reply = mcpReply(JSON.parse(line));
    if (reply) process.stdout.write(JSON.stringify(reply) + '\n');
  }
}
