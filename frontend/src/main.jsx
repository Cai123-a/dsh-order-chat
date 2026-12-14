import { StrictMode, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  ArrowRight, ArrowUp, AudioLines, BookOpen, Check, ChevronRight, CircleAlert,
  Clock3, Headphones, Keyboard, LayoutGrid, Monitor, Mouse,
  UserRound, Package, PanelRight, Plus, ReceiptText, Settings, ShoppingBag, ShoppingCart, Sparkles,
} from 'lucide-react';
import { ExtensionCenter } from './extensions.jsx';
import { Account } from './management.jsx';
import { Admin, AdminAccess } from './admin.jsx';
import { CartPage, CheckoutPage, OrderPage, Shop, StoreError, statusNames } from './storefront.jsx';
import './styles.css';

const storageKey = 'dsh-order-chat.v1';
const money = new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' });
const price = cents => money.format(cents / 100);
const starters = [
  { icon: ShoppingBag, title: '准备订单', message: '帮我下单 2 个无线鼠标' },
  { icon: ReceiptText, title: '查询最近订单', message: '查询最近订单' },
  { icon: LayoutGrid, title: '浏览商品', message: '查看商品目录' },
];
const productIcons = { 'KB-01': Keyboard, 'MS-01': Mouse, 'ST-01': Monitor, 'HD-01': Headphones };
const navigation = [
  ['shop', '商城', LayoutGrid], ['chat', 'AI 导购', Sparkles],
  ['cart', '购物车', ShoppingCart], ['orders', '我的订单', ReceiptText],
  ['account', '账号', UserRound], ['admin', '运营后台', Settings],
];

function route() {
  const [section, id] = location.hash.slice(1).split('/');
  return [navigation.some(([key]) => key === section) || ['checkout', 'extensions'].includes(section) ? section : 'shop', id];
}

async function api(path, payload, method = payload === undefined ? 'GET' : 'POST', token = sessionStorage.getItem('dsh-store-admin')) {
  const isAdmin = /^\/(admin\/|extensions)/.test(path);
  const response = await fetch('/api' + path, {
    method,
    headers: {
      ...(payload === undefined ? {} : { 'Content-Type': 'application/json' }),
      ...(isAdmin && token ? { 'X-Store-Admin': token } : {}),
    },
    ...(payload === undefined ? {} : { body: JSON.stringify(payload) }),
  });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    const error = new Error(data?.error || (response.status === 422 && '请检查填写的格式、长度及数值范围。') || '连接服务失败，请稍后重试。');
    error.status = response.status;
    throw error;
  }
  return data;
}

async function streamChat(payload, progress, signal) {
  const response = await fetch('/api/chat', {
    method: 'POST', signal, body: JSON.stringify(payload),
    headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson' },
  });
  if (!response.ok) throw new Error((await response.json()).error);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) throw new Error('导购连接中断，请重试。');
    const lines = (buffer + value).split('\n');
    buffer = lines.pop();
    for (const line of lines) {
      const update = JSON.parse(line);
      if (update.error) throw new Error(update.error);
      if (update.result) return update.result;
      progress(update.status);
    }
  }
}

function loadMessages() {
  try {
    const value = JSON.parse(localStorage.getItem(storageKey));
    return Array.isArray(value) ? value : [];
  } catch {
    return [];
  }
}

function DraftCard({ draft, busy, confirm }) {
  const confirmed = draft.status !== 'draft';
  return (
    <section className="draft" aria-label={confirmed ? '订单已确认' : '订单草稿'}>
      <div className="draft-head">
        {confirmed ? <Check size={17} /> : <ShoppingBag size={17} />}
        <strong>{confirmed ? '订单已确认' : '订单草稿'}</strong>
        <span>{confirmed ? draft.orderNo : '待确认'}</span>
      </div>
      <ul>{draft.items.map(item => (
        <li key={item.sku}><span>{item.name} × {item.quantity}</span><span>{price(item.subtotalCents)}</span></li>
      ))}</ul>
      <div className="draft-footer">
        <span>合计 <strong>{price(draft.totalCents)}</strong></span>
        {!confirmed && <button className="primary" type="button" disabled={busy} onClick={() => confirm(draft.id)}>
          去结算
        </button>}
      </div>
    </section>
  );
}

function Overview({ catalog, orders, pending, send, shown }) {
  return (
    <aside id="overview" className={'overview' + (shown ? ' overview-shown' : '')} aria-label="业务概览">
      <div className="overview-title"><h2>业务概览</h2><PanelRight size={17} /></div>
      <section className="overview-card">
        <h3><Package size={17} /> 商品目录 <span>{catalog.length || ''}</span></h3>
        <ul className="products">
          {catalog.map(item => {
            const Icon = productIcons[item.sku] || Package;
            return <li key={item.sku}>
              <div className="product-icon"><Icon size={17} /></div>
              <div><strong>{item.name}</strong><small>{item.sku}</small></div>
              <span>{price(item.priceCents)}</span>
            </li>;
          })}
          {!catalog.length && <li className="muted">暂无商品</li>}
        </ul>
      </section>
      <section className="overview-card">
        <h3><Clock3 size={17} /> 最近订单</h3>
        {orders.length ? (
          <ul className="order-list">{orders.map(order => (
            <li key={order.id}>
              <button type="button" disabled={pending} onClick={() => send('查询订单 ' + order.orderNo)}>
                <span><strong>{order.orderNo}</strong><small>{price(order.totalCents)} · {statusNames[order.status]}</small></span>
                <ChevronRight size={15} />
              </button>
            </li>
          ))}</ul>
        ) : <div className="no-orders"><ReceiptText size={21} /><p>还没有已确认的订单</p></div>}
      </section>
    </aside>
  );
}

function App() {
  const controller = useRef(null);
  const [progress, setProgress] = useState('');
  const [messages, setMessages] = useState([]);
  const [health, setHealth] = useState(null);
  const [catalog, setCatalog] = useState([]);
  const [orders, setOrders] = useState([]);
  const [input, setInput] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [showOverview, setShowOverview] = useState(false);
  const [[page, draftId], setPage] = useState(route);
  const [cart, setCart] = useState(null);
  const [adminToken, setAdminToken] = useState(() => sessionStorage.getItem('dsh-store-admin') || '');
  const boot = useRef(false);
  const feed = useRef(null);
  const field = useRef(null);

  async function refreshCommerce() {
    const [products, recent, basket] = await Promise.all([api('/catalog'), api('/orders'), api('/cart')]);
    setCatalog(products.items);
    setOrders(recent.orders);
    setCart(basket);
  }

  async function connect() {
    try {
      const status = await api('/health');
      await refreshCommerce();
      setMessages(status.user ? (await api('/history')).messages : loadMessages());
      setHealth(status);
      setError('');
    } catch {
      setError('暂时无法连接订单服务。');
    }
  }

  useEffect(() => {
    if (!boot.current) { boot.current = true; void connect(); }
  }, []);
  useEffect(() => {
    const navigate = () => { setPage(route()); setShowOverview(false); };
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);
  useEffect(() => {
    try { if (health && !health.user) localStorage.setItem(storageKey, JSON.stringify(messages.slice(-100))); } catch { /* storage unavailable */ }
    if (feed.current && messages.length) feed.current.scrollTop = feed.current.scrollHeight;
  }, [messages, pending, page]);

  async function send(value) {
    const message = value.trim();
    if (!message || pending || !health) return;
    const history = messages.slice(-10).map(({ role, content }) => ({ role, content: content.slice(0, 4000) }));
    const entry = { id: crypto.randomUUID(), role: 'user', content: message };
    setMessages(old => [...old, entry]);
    setShowOverview(false);
    setInput('');
    setError('');
    setPending(true);
    try {
      controller.current = new AbortController();
      setProgress('正在连接导购');
      const { reply, draft, warnings, products } = await streamChat({ message, history }, setProgress, controller.current.signal);
      setMessages(old => [...old, { id: crypto.randomUUID(), role: 'assistant', content: reply, draft, warnings, products }]);
    } catch (failure) {
      setMessages(old => old.filter(item => item.id !== entry.id));
      setInput(message);
      if (failure.name !== "AbortError") setError(failure.message);
    } finally {
      setPending(false);
    }
  }

  function receivedOrder(order) {
    const { delivery, ...summary } = order;
    setMessages(old => old.map(item => item.draft?.id === order.id ? { ...item, draft: summary } : item));
    setOrders(old => [order, ...old.filter(item => item.id !== order.id)]);
    location.hash = '#orders';
    void refreshCommerce().catch(failure => setError(failure.message));
  }

  function ask(message) {
    location.hash = '#chat';
    if (!pending) void send(message);
  }

  async function orderAction(number, action) {
    const { order, url } = await api('/orders/' + number + '/' + action, {});
    if (url) { location.assign(url); return; }
    setOrders(old => old.map(item => item.id === order.id ? order : item));
    if (action === 'cancel') await refreshCommerce();
  }

  async function unlock(token) {
    await api('/admin/products', undefined, 'GET', token);
    sessionStorage.setItem('dsh-store-admin', token);
    setAdminToken(token);
  }

  function logout() {
    sessionStorage.removeItem('dsh-store-admin');
    setAdminToken('');
  }

  function newChat() {
    location.hash = '#chat';
    if (health.user) void api('/history', undefined, 'DELETE').catch(failure => setError(failure.message));
    setMessages([]);
    setInput('');
    setError('');
    setShowOverview(false);
    field.current?.focus();
  }

  const busy = pending;
  const mode = !health ? '服务未连接' : health.mode === 'dsh' ? health.model : '演示模式';
  const role = adminToken || (!health?.adminProtected && !health?.user) ? 'admin' : health?.user?.role || 'customer';
  const operations = page === 'admin' || page === 'extensions';
  const title = page === 'checkout' ? '结算' : page === 'extensions' ? '扩展管理' : navigation.find(([key]) => key === page)?.[1];
  const links = navigation.map(([key, label, Icon]) => (
    <a key={key} href={'#' + key} className={'thread rail-link' + ((key === page || (key === 'admin' && operations)) ? ' active' : '')}
      aria-current={page === key ? 'page' : undefined}>
      <Icon size={17} /><span>{label}{key === 'cart' && cart?.count ? ' (' + cart.count + ')' : ''}</span>
    </a>
  ));
  return (
    <div className="app">
      <aside className="rail">
        <div className="brand"><span className="brand-icon"><AudioLines size={22} /></span><strong>AI 桌面商城</strong></div>
        <nav className="store-nav" aria-label="商城导航">{links}</nav>
        <div className="rail-footer">
          <span><BookOpen size={14} /> DeepSeek Harness</span>
          <span className="engine"><i className={health ? 'online' : ''} /> {mode}</span>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <div><span className="mobile-brand"><AudioLines size={18} /></span><h1>{title}</h1></div>
          <div className="top-actions">
            {page === 'chat' && <>
              <a className="quiet-button store-anchor" href="#account">人工客服</a>
              <button type="button" className="quiet-button chat-reset" onClick={newChat} disabled={busy}><Plus size={16} /> 新建对话</button>
              <button type="button" className="icon-button mobile-action" aria-label="业务概览" aria-controls="overview" aria-expanded={showOverview} onClick={() => setShowOverview(!showOverview)}><PanelRight size={18} /></button>
            </>}
            <span className="engine top-engine"><i className={health ? 'online' : ''} /> {mode}</span>
          </div>
        </header>
        <nav className="mobile-store-nav" aria-label="移动版商城导航">{links}</nav>
        {!health && error && page !== 'chat' && <div className="connection-notice"><StoreError text={error} /><button type="button" className="quiet-button" onClick={connect}>重试连接</button></div>}
        {page === 'account' && health && <Account onAddress={address => setHealth(old => ({...old, user: {...old.user, address}}))} request={api} user={health.user} />}
        {page === 'shop' && <Shop key={draftId} sku={draftId} request={api} products={catalog} loading={!health} ask={ask} add={async sku => setCart(await api('/cart/' + sku, { quantity: 1 }))} />}
        {page === 'cart' && <CartPage cart={cart} request={api} update={setCart} />}
        {page === 'checkout' && health && <CheckoutPage address={health.user?.address} key={draftId || 'cart'} draftId={draftId} request={api} onOrder={receivedOrder} />}
        {page === 'orders' && <OrderPage stripe={health?.stripe} orders={orders} action={orderAction} ask={ask} refresh={refreshCommerce}
          request={api} updateCase={(id, afterSale) => setOrders(old => old.map(order => order.id === id ? { ...order, afterSale } : order))} />}
        {operations && health && (role === 'customer' ? (health.adminProtected ? <AdminAccess unlock={unlock} /> : <section className="store-page">当前账号为顾客，请使用员工账号登录。</section>)
          : page === 'extensions' ? <ExtensionCenter request={api} mode={health.mode} />
            : <Admin key={draftId} initialTab={draftId} role={role} request={api} onUpdate={() => refreshCommerce().catch(failure => setError(failure.message))} logout={adminToken ? logout : null} />)}
        {page === 'chat' && <div className="workspace">
          <section className="chat" aria-label="订单对话">
            <div className={'feed' + (messages.length ? '' : ' empty-feed')} ref={feed} aria-live="polite" role="log">
              {messages.length === 0 ? (
                <div className="welcome">
                  <div className="welcome-icon"><Sparkles size={27} strokeWidth={1.7} /></div>
                  <h2>今天想选什么装备？</h2>
                  <p>按用途和预算找商品，准备订单，或查询物流进度。</p>
                  <div className="starters">
                    {starters.map(({ title, message, icon: Icon }) => (
                      <button key={title} type="button" disabled={!health} onClick={() => send(message)}>
                        <Icon size={19} className="starter-icon" />
                        <strong>{title}</strong>
                        <ArrowRight className="starter-arrow" size={15} />
                      </button>
                    ))}
                  </div>
                </div>
              ) : <div className="messages">
                {messages.map(item => (
                  <article className={'message ' + item.role} key={item.id}>
                    {item.role === 'assistant' && <span className="avatar"><Sparkles size={17} /></span>}
                    <div className="message-body">
                      <p>{item.content}</p>
                      {!item.draft && item.products?.map(sku => {
                        const product = catalog.find(row => row.sku === sku);
                        return product && <a className="chat-product" key={sku} href={'#shop/' + sku}>
                          <strong>{product.name} {product.variant}</strong> {price(product.priceCents)} · 余 {product.stock} 件
                        </a>;
                      })}
                      {item.draft && <DraftCard draft={item.draft} busy={busy} confirm={id => { location.hash = '#checkout/' + id; }} />}
                      {Boolean(item.warnings?.length) && <ul className="extension-warnings" aria-label="扩展状态">
                        {item.warnings.map(warning => <li key={warning}>{warning}</li>)}
                      </ul>}
                    </div>
                  </article>
                ))}
                {pending && <div className="message assistant"><span className="avatar"><Sparkles size={17} /></span><div className="message-body"><p>{progress}…</p><button type="button" className="quiet-button" onClick={() => controller.current?.abort()}>停止等待</button></div></div>}
              </div>}
            </div>
            <div className="compose-area">
              {error && <div className="notice" role="alert"><CircleAlert size={17} /><span>{error}</span>{!health && <button type="button" onClick={connect}>重试连接</button>}</div>}
              <form className="composer" onSubmit={event => { event.preventDefault(); void send(input); }}>
                <label className="sr-only" htmlFor="message">输入订单问题</label>
                <textarea id="message" ref={field} rows={2} value={input} maxLength={2000}
                  placeholder="例如，帮我下单 2 个无线鼠标"
                  onChange={event => setInput(event.target.value)}
                  onKeyDown={event => {
                    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                      event.preventDefault();
                      void send(input);
                    }
                  }}
                />
                <button className="send" type="submit" aria-label="发送消息" disabled={!input.trim() || busy || !health}><ArrowUp size={20} /></button>
              </form>
              <p className="composer-hint">Enter 发送 · Shift + Enter 换行</p>
            </div>
          </section>
          <Overview catalog={catalog} orders={orders} send={send} pending={busy || !health} shown={showOverview} />
        </div>}
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>);
