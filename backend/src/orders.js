import { mkdirSync } from 'node:fs';
import { dirname } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { z } from 'zod';

export const catalog = Object.freeze([
  Object.freeze({ sku: 'KB-01', name: '机械键盘', priceCents: 29900 }),
  Object.freeze({ sku: 'MS-01', name: '无线鼠标', priceCents: 8900 }),
  Object.freeze({ sku: 'ST-01', name: '桌面支架', priceCents: 12900 }),
  Object.freeze({ sku: 'HD-01', name: '降噪耳机', priceCents: 45900 }),
]);

export const orderInput = z.object({
  items: z.array(z.object({
    sku: z.string().trim().toUpperCase(),
    quantity: z.number().int().min(1).max(99),
  })).min(1).max(catalog.length),
});

export class OrderError extends Error {}

function fromRow(row) {
  if (!row) return null;
  return {
    id: row.id,
    orderNo: row.order_no,
    items: JSON.parse(row.items),
    totalCents: row.total_cents,
    status: row.confirmed_at ? 'confirmed' : 'draft',
    createdAt: row.created_at,
    confirmedAt: row.confirmed_at,
  };
}

export function openOrders(filename) {
  if (filename !== ':memory:') mkdirSync(dirname(filename), { recursive: true });
  const db = new DatabaseSync(filename);
  db.exec(`
    PRAGMA busy_timeout = 5000;
    PRAGMA journal_mode = WAL;
    CREATE TABLE IF NOT EXISTS orders (
      id TEXT PRIMARY KEY,
      order_no TEXT NOT NULL UNIQUE,
      items TEXT NOT NULL,
      total_cents INTEGER NOT NULL CHECK (total_cents > 0),
      created_at TEXT NOT NULL,
      confirmed_at TEXT
    ) STRICT;
    CREATE INDEX IF NOT EXISTS orders_confirmed_at ON orders(confirmed_at DESC);
  `);
  const find = db.prepare('SELECT * FROM orders WHERE id = ?');
  const byNumber = db.prepare('SELECT * FROM orders WHERE order_no = ? AND confirmed_at IS NOT NULL');
  const recent = db.prepare('SELECT * FROM orders WHERE confirmed_at IS NOT NULL ORDER BY confirmed_at DESC, rowid DESC LIMIT ?');
  const insert = db.prepare(`
    INSERT INTO orders(id, order_no, items, total_cents, created_at) VALUES (?, ?, ?, ?, ?)
    ON CONFLICT(id) DO NOTHING
  `);
  const confirm = db.prepare('UPDATE orders SET confirmed_at = ? WHERE id = ? AND confirmed_at IS NULL');

  return {
    createDraft(id, input) {
      const parsed = orderInput.safeParse(input);
      if (!parsed.success) throw new OrderError('请选择目录中的商品，每项数量须为 1–99 的整数。');
      const quantities = new Map();
      for (const { sku, quantity } of parsed.data.items) {
        const total = (quantities.get(sku) ?? 0) + quantity;
        if (total > 99) throw new OrderError('每种商品最多购买 99 件。');
        quantities.set(sku, total);
      }
      const items = Array.from(quantities, ([sku, quantity]) => {
        const product = catalog.find(item => item.sku === sku);
        if (!product) throw new OrderError('目录中没有商品 ' + sku + '。');
        return { ...product, quantity, subtotalCents: product.priceCents * quantity };
      });
      const totalCents = items.reduce((total, item) => total + item.subtotalCents, 0);
      const orderNo = 'ORD-' + id.replaceAll('-', '').slice(0, 12).toUpperCase();
      insert.run(id, orderNo, JSON.stringify(items), totalCents, new Date().toISOString());
      return fromRow(find.get(id));
    },
    getDraft(id) {
      const draft = fromRow(find.get(id));
      return draft?.status === 'draft' ? draft : null;
    },
    confirm(id) {
      confirm.run(new Date().toISOString(), id);
      return fromRow(find.get(id));
    },
    get(orderNo) {
      return fromRow(byNumber.get(orderNo.trim().toUpperCase()));
    },
    list(limit = 10) {
      return recent.all(limit).map(fromRow);
    },
    close() {
      db.close();
    },
  };
}
