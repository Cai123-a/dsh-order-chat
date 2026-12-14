import { StrictMode, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  ArrowRight, ArrowUp, AudioLines, BookOpen, Check, ChevronRight, CircleAlert,
  Clock3, Headphones, Keyboard, LayoutGrid, MessageSquare, Monitor, Mouse,
  Package, PanelRight, Plug2, Plus, ReceiptText, ShoppingBag, Sparkles,
} from 'lucide-react';
import { ExtensionCenter } from './extensions.jsx';
import './styles.css';

const storageKey = 'dsh-order-chat.v1';
const money = new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' });
const price = cents => money.format(cents / 100);
const starters = [
  { icon: ShoppingBag, title: '创建订单', message: '帮我下单 2 个无线鼠标' },
  { icon: ReceiptText, title: '查询最近订单', message: '查询最近订单' },
  { icon: LayoutGrid, title: '浏览商品', message: '查看商品目录' },
];
const productIcons = { 'KB-01': Keyboard, 'MS-01': Mouse, 'ST-01': Monitor, 'HD-01': Headphones };

async function api(path, payload, method = payload === undefined ? 'GET' : 'POST') {
  const response = await fetch('/api' + path, {
    method,
    ...(payload === undefined ? {} : {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) throw new Error(data?.error || '连接服务失败，请稍后重试。');
  return data;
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
  const confirmed = draft.status === 'confirmed';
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
          {busy ? '正在提交…' : '确认下单'}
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
                <span><strong>{order.orderNo}</strong><small>{price(order.totalCents)} · 已确认</small></span>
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
  const [messages, setMessages] = useState(loadMessages);
  const [health, setHealth] = useState(null);
  const [catalog, setCatalog] = useState([]);
  const [orders, setOrders] = useState([]);
  const [input, setInput] = useState('');
  const [pending, setPending] = useState(false);
  const [confirming, setConfirming] = useState(null);
  const [error, setError] = useState('');
  const [showOverview, setShowOverview] = useState(false);
  const [showExtensions, setShowExtensions] = useState(() => location.hash === '#extensions');
  const feed = useRef(null);
  const field = useRef(null);

  async function connect() {
    setError('');
    try {
      const [status, products, recent] = await Promise.all([api('/health'), api('/catalog'), api('/orders')]);
      setHealth(status);
      setCatalog(products.items);
      setOrders(recent.orders);
    } catch {
      setError('暂时无法连接订单服务。');
    }
  }

  useEffect(() => { void connect(); }, []);
  useEffect(() => {
    const navigate = () => setShowExtensions(location.hash === '#extensions');
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);
  useEffect(() => {
    try { localStorage.setItem(storageKey, JSON.stringify(messages.slice(-100))); } catch { /* storage unavailable */ }
    if (feed.current && messages.length) feed.current.scrollTop = feed.current.scrollHeight;
  }, [messages, pending, showExtensions]);

  async function send(value) {
    const message = value.trim();
    if (!message || pending || confirming || !health) return;
    const history = messages.slice(-10).map(({ role, content }) => ({ role, content: content.slice(0, 4000) }));
    const entry = { id: crypto.randomUUID(), role: 'user', content: message };
    setMessages(old => [...old, entry]);
    setShowOverview(false);
    setInput('');
    setError('');
    setPending(true);
    try {
      const { reply, draft, warnings } = await api('/chat', { message, history });
      setMessages(old => [...old, { id: crypto.randomUUID(), role: 'assistant', content: reply, draft, warnings }]);
    } catch (failure) {
      setMessages(old => old.filter(item => item.id !== entry.id));
      setInput(message);
      setError(failure.message);
    } finally {
      setPending(false);
    }
  }

  async function confirm(id) {
    setConfirming(id);
    setError('');
    try {
      const { order } = await api('/drafts/' + id + '/confirm', {});
      setMessages(old => old.map(item => item.draft?.id === id ? { ...item, draft: order } : item));
      setOrders(old => [order, ...old.filter(item => item.id !== id)].slice(0, 10));
    } catch (failure) {
      setError(failure.message);
    } finally {
      setConfirming(null);
    }
  }

  function newChat() {
    if (showExtensions) location.hash = '#chat';
    setMessages([]);
    setInput('');
    setError('');
    setShowOverview(false);
    field.current?.focus();
  }

  const busy = pending || confirming !== null;
  const mode = !health ? '服务未连接' : health.mode === 'dsh' ? health.model : '演示模式';
  const threadName = messages.find(item => item.role === 'user')?.content || '当前对话';
  return (
    <div className="app">
      <aside className="rail">
        <div className="brand"><span className="brand-icon"><AudioLines size={22} /></span><strong>订单助手</strong></div>
        <button type="button" className="new-chat" onClick={newChat} disabled={busy}><Plus size={18} /> 新建对话</button>
        <div className="rail-caption">对话</div>
        <a href="#chat" className={'thread rail-link' + (showExtensions ? '' : ' active')} aria-current={showExtensions ? undefined : 'page'}>
          <MessageSquare size={17} /><span title={threadName}>{threadName}</span>
        </a>
        <a href="#extensions" className={'thread rail-link' + (showExtensions ? ' active' : '')} aria-current={showExtensions ? 'page' : undefined}>
          <Plug2 size={17} /><span>扩展管理</span>
        </a>
        <div className="rail-footer">
          <span><BookOpen size={14} /> DeepSeek Harness</span>
          <span className="engine"><i className={health ? 'online' : ''} /> {mode}</span>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <div><span className="mobile-brand"><AudioLines size={18} /></span>{!showExtensions && <h1>订单对话</h1>}</div>
          <div className="top-actions">
            <a className="extension-mobile-link" href={showExtensions ? '#chat' : '#extensions'} aria-label={showExtensions ? '返回对话' : '扩展管理'}>
              {showExtensions ? <MessageSquare size={17} /> : <Plug2 size={17} />}
            </a>
            {!showExtensions && <>
              <button type="button" className="icon-button mobile-action" aria-label="新建对话" onClick={newChat} disabled={busy}><Plus size={19} /></button>
              <button type="button" className="icon-button mobile-action" aria-label="业务概览" aria-controls="overview" aria-expanded={showOverview} onClick={() => setShowOverview(!showOverview)}><PanelRight size={18} /></button>
            </>}
            <span className="engine top-engine"><i className={health ? 'online' : ''} /> {mode}</span>
          </div>
        </header>
        {showExtensions ? <ExtensionCenter request={api} mode={health?.mode} /> : <div className="workspace">
          <section className="chat" aria-label="订单对话">
            <div className={'feed' + (messages.length ? '' : ' empty-feed')} ref={feed} aria-live="polite" role="log">
              {messages.length === 0 ? (
                <div className="welcome">
                  <div className="welcome-icon"><Sparkles size={27} strokeWidth={1.7} /></div>
                  <h2>今天想处理什么订单？</h2>
                  <p>用一句话创建订单、查询订单或查看商品。</p>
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
                      {item.draft && <DraftCard draft={item.draft} busy={busy} confirm={confirm} />}
                      {Boolean(item.warnings?.length) && <ul className="extension-warnings" aria-label="扩展状态">
                        {item.warnings.map(warning => <li key={warning}>{warning}</li>)}
                      </ul>}
                    </div>
                  </article>
                ))}
                {pending && <div className="message assistant"><span className="avatar"><Sparkles size={17} /></span><div className="message-body"><p>正在处理…</p></div></div>}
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
