import { useEffect, useRef, useState } from 'react';
import { Store, Workflow, ShieldCheck, RefreshCw, LogOut } from 'lucide-react';
import { ExtensionCenter } from './extensions.jsx';
import { Analytics, Ontology } from './ontology.jsx';
import { Management, Tickets } from './management.jsx';
import { statusNames, OrderCard, StoreError, price } from './storefront.jsx';
import { AfterSalesAdmin, InventoryLog } from './operations.jsx';

const blank = { sku: '', name: '', category: '', description: '', priceCents: 100, stock: 0, active: true, imageUrl: '' };

export function AdminAccess({ unlock }) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    const token = new FormData(event.currentTarget).get('token');
    setBusy(true);
    setError('');
    try { await unlock(token.trim()); }
    catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  return <section className="store-page"><form className="store-card store-form access-form" onSubmit={submit}>
    <h2>运营后台</h2><StoreError text={error} />
    <label>管理口令<input name="token" type="password" autoComplete="current-password" required /></label>
    <button className="primary" disabled={busy} type="submit">进入后台</button>
  </form></section>;
}

function ProductForm({ item, save, close, busy }) {
  const isNew = !item.sku;
  const form = useRef(null);
  useEffect(() => { form.current?.scrollIntoView({ block: 'nearest' }); }, []);
  function submit(event) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    void save({
      sku: isNew ? fields.get('sku') : item.sku,
      family: fields.get('family'), variant: fields.get('variant'),
      name: fields.get('name'), category: fields.get('category'), description: fields.get('description'),
      priceCents: Math.round(Number(fields.get('price')) * 100), stock: Number(fields.get('stock')),
      active: fields.has('active'), imageUrl: fields.get('imageUrl'),
      ...(isNew ? {} : { expectedStock: item.stock }),
    }, isNew);
  }
  return <form ref={form} className="store-form store-card" onSubmit={submit}>
    <h2>{isNew ? '新增商品' : '编辑 ' + item.name}</h2>
    {isNew && <label>商品编号<input name="sku" placeholder="例如 ACC-01" required maxLength={20} /></label>}
    <label>商品名称<input name="name" defaultValue={item.name} maxLength={100} required /></label>
    <label>款式组<input name="family" defaultValue={item.family} maxLength={60} /></label>
    <label>规格<input name="variant" defaultValue={item.variant} maxLength={60} placeholder="例如 黑色 · 87 键" /></label>
    <label>商品分类<input name="category" defaultValue={item.category} maxLength={100} required /></label>
    <label>商品介绍<textarea name="description" defaultValue={item.description} rows={2} maxLength={500} /></label>
    <label>价格（元）<input name="price" type="number" min="0.01" max="1000000" step="0.01" defaultValue={item.priceCents / 100} required /></label>
    <label>可售库存<input name="stock" type="number" min="0" max="100000" step="1" defaultValue={item.stock} required /></label>
    <label>图片链接<input name="imageUrl" type="url" defaultValue={item.imageUrl} placeholder="https://" /></label>
    <label className="store-checkbox"><input name="active" type="checkbox" defaultChecked={item.active} /> 在售</label>
    <div className="store-actions"><button className="primary" type="submit" disabled={busy}>保存商品</button>
      <button className="quiet-button" type="button" disabled={busy} onClick={close}>取消编辑</button></div>
  </form>;
}

const groups = [
  {
    title: '商城运营', icon: Store,
    pages: {
      report: '经营看板', analytics: '经营分析', products: '商品与库存', movements: '库存流水',
      orders: '订单履约', 'after-sales': '售后管理', tickets: '客服工单', coupons: '优惠券',
    },
  },
  { title: '技术配置', icon: Workflow, pages: { ontology: 'Ontology 本体', mcp: 'MCP 服务', skill: 'Skills' } },
  { title: '系统管理', icon: ShieldCheck, pages: { team: '账号与审计' } },
];

function navigate(key) {
  location.hash = '#admin/' + key;
}

const access = {
  admin: groups.flatMap(group => Object.keys(group.pages)), operator: ['products', 'movements', 'coupons'],
  warehouse: ['orders', 'movements'], service: ['after-sales', 'tickets', 'orders'], finance: ['report'],
};

export function Admin({ request, onUpdate, logout, role, section, mode }) {
  const allowed = access[role];
  const tab = allowed.includes(section) ? section : allowed[0];
  const visible = groups.filter(group => allowed.some(key => Object.hasOwn(group.pages, key)));
  const active = visible.find(group => Object.hasOwn(group.pages, tab));
  const needsProducts = ['products', 'movements', 'analytics'].includes(tab);
  const needsOrders = tab === 'orders';
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [stage, setStage] = useState('');
  const sequence = useRef(0);
  const [products, setProducts] = useState([]);
  const [orders, setOrders] = useState([]);
  const [editing, setEditing] = useState(null);
  const [shipping, setShipping] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);

  async function load() {
    const version = ++sequence.current;
    setError('');
    try {
      const [stock, sales] = await Promise.all([
        needsProducts ? request(allowed.includes('products') ? '/admin/products' : '/catalog') : { items: [] },
        needsOrders ? request('/admin/orders?' + new URLSearchParams({ page, search, stage })) : { orders: [] },
      ]);
      if (version !== sequence.current) return;
      setProducts(stock.items);
      setOrders(sales.orders);
      setEditing(null);
    } catch (failure) {
      if (version === sequence.current) setError(failure.message);
    }
  }
  useEffect(() => {
    setShipping(null);
    void load();
    return () => { sequence.current++; };
  }, [tab, page, stage, search]);

  async function save(fields, isNew) {
    setError('');
    setBusy(true);
    try {
      const { product } = await request('/admin/products' + (isNew ? '' : '/' + fields.sku), fields, isNew ? 'POST' : 'PUT');
      setProducts(old => [...old.filter(item => item.sku !== product.sku), product].sort((a, b) => a.sku.localeCompare(b.sku)));
      setEditing(null);
      void onUpdate();
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  async function dispatch(event, order) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError('');
    try {
      const { order: updated } = await request('/admin/orders/' + order.orderNo + '/ship', data);
      setOrders(old => old.map(item => item.id === updated.id ? updated : item));
      setShipping(null);
      void onUpdate();
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  return <section className="store-page">
    <header className="admin-nav">
      <div className="admin-nav-head">
        {visible.length > 1 && <nav aria-label="后台分区">
          {visible.map(group => {
            const Icon = group.icon;
            const first = Object.keys(group.pages).find(key => allowed.includes(key));
            return <a key={group.title} href={'#admin/' + (group === active ? tab : first)}
              aria-current={group === active ? 'location' : undefined}><Icon size={17} />{group.title}</a>;
          })}
        </nav>}
        <div className="admin-tools">
          {!['ontology', 'skill', 'mcp'].includes(tab) && <button className="quiet-button" type="button"
            aria-label="刷新" title="刷新" onClick={() => { setRevision(value => value + 1); void load(); }}>
            <RefreshCw size={15} /><span>刷新</span></button>}
          {logout && <button className="quiet-button" type="button" aria-label="退出后台" title="退出后台" onClick={logout}>
            <LogOut size={15} /><span>退出后台</span></button>}
        </div>
      </div>
      <nav className="admin-sections" aria-label={active.title + '功能'}>
        {Object.entries(active.pages).filter(([key]) => allowed.includes(key)).map(([key, label]) =>
          <a key={key} href={'#admin/' + key} aria-current={tab === key ? 'page' : undefined}>{label}</a>)}
      </nav>
    </header>
    <StoreError text={error} />
    {tab === 'ontology' && <Ontology request={request} navigate={navigate} onUpdate={onUpdate} />}
    {tab === 'analytics' && <Analytics key={revision} request={request} products={products} mode={mode} navigate={navigate} />}
    {['mcp', 'skill'].includes(tab) && <ExtensionCenter key={tab} request={request} mode={mode} kind={tab} />}
    {['report', 'team', 'coupons'].includes(tab) && <Management key={tab + revision} request={request} tab={tab} />}
    {tab === 'tickets' && <Tickets request={request} staff key={revision} />}
    {tab === 'movements' && <InventoryLog request={request} products={products} revision={revision} />}
    {tab === 'after-sales' && <AfterSalesAdmin request={request} revision={revision} onUpdate={() => {
      void load();
      return onUpdate();
    }} />}
    {tab === 'products' && <>
      {!editing && <button className="primary admin-create" type="button" onClick={() => setEditing(blank)}>新增商品</button>}
      {editing && <ProductForm key={editing.sku || 'new'} item={editing} save={save} close={() => setEditing(null)} busy={busy} />}
      <div className="store-stack">{products.map(item => <article className="store-card store-line" key={item.sku}>
        <div><h3>{item.name} {item.variant}</h3><p>{item.sku} · {item.category} · {price(item.priceCents)} · 库存 {item.stock} · {item.active ? '在售' : '已下架'}</p></div>
        <button className="quiet-button" type="button" disabled={busy} onClick={() => setEditing(item)}>编辑</button>
      </article>)}</div>
    </>}
    {tab === 'orders' && <div className="store-stack">
      <div className="store-toolbar">
        <input placeholder="搜索订单号" value={search} onChange={e => { setPage(1); setSearch(e.target.value); }} />
        <select aria-label="订单状态" value={stage} onChange={e => { setPage(1); setStage(e.target.value); }}>
          <option value="">全部状态</option>
          {Object.entries(statusNames).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <button className="quiet-button" disabled={page === 1} onClick={() => setPage(page - 1)}>上一页</button>
        第 {page} 页
        <button className="quiet-button" disabled={orders.length < 25} onClick={() => setPage(page + 1)}>下一页</button>
      </div>
      {!orders.length && <p className="store-empty">暂无已提交的订单。</p>}
      {orders.map(order => <OrderCard order={order} key={order.id}>
        {order.delivery && <p>{order.delivery.name} · {order.delivery.phone} · {order.delivery.address}</p>}
        {role !== 'service' && order.status === 'paid' && (order.afterSale?.kind === 'cancel_paid' && order.afterSale.state === 'pending'
          ? <span>等待客服处理取消申请</span>
          : shipping === order.id
          ? <form className="ship-form" onSubmit={event => dispatch(event, order)}>
            <input name="carrier" aria-label="承运商" placeholder="承运商" required maxLength={100} />
            <input name="number" aria-label="运单号" placeholder="运单号" required maxLength={100} />
            <button className="primary" type="submit" disabled={busy}>确认发货</button>
          </form>
          : <button className="primary" type="button" onClick={() => setShipping(order.id)}>录入发货</button>)}
      </OrderCard>)}
    </div>}
  </section>;
}
