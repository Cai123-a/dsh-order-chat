import { useEffect, useRef, useState } from 'react';
import { ArrowRight, Headphones, Keyboard, Monitor, Mouse, Package, ShoppingBag, Sparkles, Truck } from 'lucide-react';

const money = new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' });
export const price = cents => money.format(cents / 100);
export const statusNames = {
  pending_payment: '待付款', paid: '待发货', shipped: '待收货', completed: '已完成', cancelled: '已取消',
  refunding: '退款处理中', refunded: '已退款', confirmed: '旧版订单',
};
export const afterSaleNames = {
  pending: '待审核', awaiting_shipment: '待寄回', in_transit: '待商家收货', refunded: '已受理退款', rejected: '已驳回',
};
export const afterSaleKinds = { cancel_paid: '付款后取消', return: '退货' };
const icons = { 'KB-01': Keyboard, 'MS-01': Mouse, 'ST-01': Monitor, 'HD-01': Headphones };

export function StoreError({ text }) {
  return text && <p className="notice" role="alert">{text}</p>;
}

function ProductVisual({ item }) {
  const Icon = icons[item.sku] || Package;
  const [failed, setFailed] = useState(false);
  return (
    <div className={'product-photo tone-' + (item.sku.slice(0, 2).toLowerCase())}>
      {item.imageUrl && !failed ? <img src={item.imageUrl} alt={item.name} loading="lazy" onError={() => setFailed(true)} /> : <Icon size={66} strokeWidth={1.25} aria-hidden="true" />}
    </div>
  );
}

function Reviews({ sku, request }) {
  const [reviews, setReviews] = useState([]);
  const [error, setError] = useState('');
  const path = '/reviews/' + sku;
  async function load() {
    try { setReviews((await request(path)).items); }
    catch (failure) { setError(failure.message); }
  }
  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    try {
      await request(path, { stars: Number(data.stars), body: data.body }, 'PUT');
      setError('');
      form.reset();
      await load();
    } catch (failure) { setError(failure.message); }
  }
  return <details onToggle={event => { if (event.currentTarget.open) void load(); }}>
    <summary>查看评价</summary>
    {reviews.map((row, i) => <p key={i}>{'★'.repeat(row.stars)} · {row.body}</p>)}
    <form className="store-form" onSubmit={submit}>
      <label>收货后评分<select name="stars">{[5,4,3,2,1].map(n => <option key={n}>{n}</option>)}</select></label>
      <textarea name="body" aria-label="评价内容" placeholder="分享使用感受" required maxLength={100} />
      <button className="quiet-button">发布评价</button>
      <StoreError text={error} />
    </form>
  </details>;
}

export function Shop({ products, add, ask, loading, sku, request }) {
  const [filter, setFilter] = useState(sku || '');
  const [category, setCategory] = useState('');
  const [sort, setSort] = useState('catalog');
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const categories = [...new Set(products.map(item => item.category))];
  const query = filter.trim().toLowerCase();
  const visible = products.filter(item => (!category || item.category === category)
    && [item.name, item.sku, item.description, item.category, item.family, item.variant].some(value => value?.toLowerCase().includes(query)));
  if (sort !== 'catalog') visible.sort((a, b) => (a.priceCents - b.priceCents) * (sort === 'low' ? 1 : -1));

  async function addItem(item) {
    setBusy(item.sku);
    setNotice('');
    setError('');
    try {
      await add(item.sku);
      setNotice(item.name + '已加入购物车。');
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy('');
    }
  }
  return (
    <section className="store-page">
      <div className="store-hero">
        <div><h2>选好桌面装备</h2><p>从键鼠到音频设备，快速找到适合你预算的商品。</p>
          <button className="shop-button" type="button" disabled={loading} onClick={() => ask('请推荐 300 元以内、有库存的桌面装备')}><Sparkles size={17} /> 让 AI 帮我挑选 <ArrowRight size={16} /></button>
        </div>
        <div className="hero-motif" aria-hidden="true"><Monitor size={114} strokeWidth={1} /><Keyboard size={59} strokeWidth={1.5} /></div>
      </div>
      <div className="store-toolbar">
        <h2>商品目录</h2>
        <input aria-label="搜索商品" placeholder="搜索名称、商品编号" value={filter} onChange={event => setFilter(event.target.value)} />
        <select aria-label="商品分类" value={category} onChange={event => setCategory(event.target.value)}>
          <option value="">全部分类</option>{categories.map(item => <option key={item}>{item}</option>)}
        </select>
        <select aria-label="排序" value={sort} onChange={event => setSort(event.target.value)}>
          <option value="catalog">默认排序</option><option value="low">价格从低到高</option><option value="high">价格从高到低</option>
        </select>
      </div>
      <StoreError text={error} />
      {notice && <p className="store-success" role="status">{notice} <a href="#cart">查看购物车</a></p>}
      {!loading && !visible.length && <p className="store-empty">没有找到匹配的商品。</p>}
      <div className="product-grid">
        {visible.map(item => <article className="store-card product-card" key={item.sku}>
          <ProductVisual key={item.imageUrl} item={item} />
          <div className="product-copy"><small>{item.category} · {item.sku}</small><h3>{item.name} {item.variant}</h3><p>{item.description} {item.family}</p>
            {item.family && <div className="store-actions">{products.filter(row => row.family === item.family).map(row =>
              <a key={row.sku} href={'#shop/' + row.sku}>{row.variant || row.sku}</a>)}</div>}
            <Reviews sku={item.sku} request={request} />
            <div className="product-price"><strong>{price(item.priceCents)}</strong><small>{item.stock ? '库存 ' + item.stock : '暂时缺货'}</small></div>
            <div className="store-actions">
              <button className="primary" disabled={!item.stock || Boolean(busy)} onClick={() => addItem(item)} type="button"><ShoppingBag size={15} /> 加入购物车</button>
              <button className="quiet-button" onClick={() => ask('介绍一下 ' + item.name + '（' + item.sku + '）的价格和库存')} type="button">问 AI</button>
            </div>
          </div>
        </article>)}
      </div>
    </section>
  );
}

export function CartPage({ cart, request, update }) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function change(sku, quantity) {
    setBusy(true);
    setError('');
    try { update(await request('/cart/' + sku, { quantity }, 'PUT')); }
    catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  if (!cart) return null;
  return <section className="store-page">
    <StoreError text={error} />
    {!cart.items.length ? <div className="store-empty"><ShoppingBag size={26} /><p>购物车还没有商品。</p><a href="#shop">浏览商品</a></div> : <div className="store-columns">
      <div className="store-stack">{cart.items.map(item => <article className="store-card store-line" key={item.sku}>
        <div><h3>{item.name}</h3><p>{price(item.priceCents)} · {item.available ? '库存 ' + item.stock : '缺货或已下架'}</p></div>
        <div className="store-actions">
          <button className="quiet-button" type="button" disabled={busy || item.quantity <= 1 || !item.stock || !item.active} aria-label={'减少' + item.name}
            onClick={() => change(item.sku, Math.min(item.quantity - 1, item.stock))}>−</button>
          <span>{item.quantity}</span>
          <button className="quiet-button" type="button" disabled={busy || item.quantity >= Math.min(item.stock, 99) || !item.active} aria-label={'增加' + item.name} onClick={() => change(item.sku, item.quantity + 1)}>+</button>
          <button className="quiet-button" type="button" disabled={busy} onClick={() => change(item.sku, 0)}>移除</button>
        </div>
      </article>)}</div>
      <aside className="store-card bill"><h2>购物车小计</h2><p>共 {cart.count} 件商品</p><strong>{price(cart.subtotalCents)}</strong>
        {cart.items.every(item => item.available) ? <a className="primary store-anchor" href="#checkout">去结算 <ArrowRight size={16} /></a> : <p>请移除缺货商品或修改数量。</p>}
      </aside>
    </div>}
  </section>;
}

export function CheckoutPage({ address, draftId, request, onOrder }) {
  const [quote, setQuote] = useState(null);
  const [coupon, setCoupon] = useState('');
  const [applied, setApplied] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const key = useRef(null);
  const lookup = draftId ? { draftId } : {};

  async function refresh(value) {
    setBusy(true);
    setError('');
    try {
      setQuote(await request('/checkout/quote', { ...lookup, coupon: value }));
      setApplied(value);
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  useEffect(() => { void refresh(''); }, [draftId]);

  async function submit(event) {
    event.preventDefault();
    const delivery = Object.fromEntries(new FormData(event.currentTarget));
    key.current ||= crypto.randomUUID();
    setBusy(true);
    setError('');
    try {
      const { order } = await request('/checkout', {
        ...lookup, coupon: applied, delivery, key: key.current, version: quote.version,
      });
      onOrder(order);
    } catch (failure) {
      setError(failure.message);
      if (failure.status === 409) {
        try { setQuote(await request('/checkout/quote', { ...lookup, coupon: applied })); }
        catch { /* Keep the checkout error visible. */ }
      }
    } finally { setBusy(false); }
  }

  return <section className="store-page">
    <StoreError text={error} />
    {quote && !quote.items.length && <p className="store-empty">购物车为空。 <a href="#shop">浏览商品</a></p>}
    {quote?.items.length > 0 && <div className="store-columns">
      <form className="store-card store-form" onSubmit={submit}>
        <h2><Truck size={20} /> 收货信息</h2>
        <label>收件人<input name="name" defaultValue={address?.name} autoComplete="shipping name" required maxLength={100} /></label>
        <label>联系电话<input name="phone" defaultValue={address?.phone} type="tel" autoComplete="shipping tel" required minLength={7} maxLength={22} /></label>
        <label>收货地址<textarea name="address" defaultValue={address?.address} autoComplete="shipping street-address" required minLength={5} maxLength={250} rows={3} /></label>
        <button className="primary" type="submit" disabled={busy}>提交订单</button>
        <p className="muted">订单提交后可在「我的订单」进行测试付款。</p>
      </form>
      <aside className="store-card bill">
        <h2>订单摘要</h2>
        <ul>{quote.items.map(item => <li key={item.sku}><span>{item.name} × {item.quantity}</span><span>{price(item.subtotalCents)}</span></li>)}</ul>
        <div className="coupon-row"><input aria-label="优惠码" placeholder="优惠码" value={coupon} onChange={event => setCoupon(event.target.value)} />
          <button className="quiet-button" type="button" disabled={busy} onClick={() => refresh(coupon.trim().toUpperCase())}>应用</button></div>
        <ul><li><span>商品小计</span><span>{price(quote.subtotalCents)}</span></li>
          <li><span>运费</span><span>{price(quote.shippingCents)}</span></li>
          {quote.discountCents > 0 && <li><span>优惠</span><span>−{price(quote.discountCents)}</span></li>}
          <li><strong>合计</strong><strong>{price(quote.totalCents)}</strong></li></ul>
      </aside>
    </div>}
  </section>;
}

export function OrderCard({ order, details, children }) {
  return <article className="store-card order-card">
    <header><div><h3>{order.orderNo}</h3><small>{new Date(order.confirmedAt).toLocaleString('zh-CN')}</small></div>
      <span className={'order-state state-' + order.status}>{statusNames[order.status]}</span></header>
    <ul>{order.items.map(item => <li key={item.sku}><span>{item.name} × {item.quantity}</span><span>{price(item.subtotalCents)}</span></li>)}</ul>
    {order.expiresAt && <p>请在 {new Date(order.expiresAt).toLocaleString('zh-CN')} 前完成付款</p>}
    {order.events?.length > 0 && <details><summary>订单进度</summary>{order.events.map((row, i) =>
      <p key={i}>{new Date(row.created).toLocaleString('zh-CN')} · {(row.event === 'refunded' ? '全额退款申请已受理' : statusNames[row.event]) || (row.event === 'arrived' ? '渠道退款成功' : row.event === 'expired' ? '超时关闭' : '部分退款')}</p>)}</details>}
    {order.tracking && <p className="order-tracking"><Truck size={16} /> {order.tracking.carrier} · {order.tracking.number}</p>}
    {details}
    <footer><strong>合计 {price(order.totalCents)}</strong>{children}</footer>
  </article>;
}

function CustomerAfterSale({ order, request, update }) {
  const [opening, setOpening] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const current = order.afterSale;
  const requesting = ['paid', 'shipped', 'completed'].includes(order.status) && (!current || ['rejected', 'refunded'].includes(current.state));
  const isReturn = order.status !== 'paid';
  if (!current && !requesting) return null;

  async function submit(event, tracking = false) {
    event.preventDefault();
    setError('');
    setBusy(true);
    const data = Object.fromEntries(new FormData(event.currentTarget));
    try {
      if (!tracking && isReturn) {
        data.quantities = Object.fromEntries(order.items.map(item => [item.sku, Number(data['qty-' + item.sku])]));
      }
      const { afterSale } = tracking
        ? await request('/after-sales/' + current.id + '/tracking', data)
        : await request('/orders/' + order.orderNo + '/after-sale', { kind: isReturn ? 'return' : 'cancel_paid', ...data });
      update(order.id, afterSale);
      setOpening(false);
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  return <div className="after-sale-box">
    {current && <>
      <p><strong>{afterSaleKinds[current.kind]}</strong><span className="order-state">{afterSaleNames[current.state]}</span></p>
      {current.note && <p>处理说明：{current.note}</p>}
      {current.returnAddress && <p>退货收件信息：{current.returnAddress}</p>}
      {current.tracking && <p>退货物流：{current.tracking.carrier} · {current.tracking.number}</p>}
      {current.state === 'refunded' && <p>退款渠道 {current.channel || '本地模拟'} · 金额 {price(current.refundCents)}</p>}
      {current.state === 'awaiting_shipment' && <form className="ship-form" onSubmit={event => submit(event, true)}>
        <input name="carrier" aria-label="退货承运商" placeholder="退货承运商" required maxLength={100} />
        <input name="number" aria-label="退货运单号" placeholder="退货运单号" required maxLength={100} />
        <button className="primary" type="submit" disabled={busy}>提交退货运单</button>
      </form>}
    </>}
    {requesting && (opening ? <form className="after-sale-form" onSubmit={submit}>
      {isReturn && order.items.map(item => <label key={item.sku}>{item.name} · 退货数量
        <input type="number" name={'qty-' + item.sku} min="0" max={order.remaining[item.sku]} defaultValue={order.remaining[item.sku]} required />
      </label>)}
      <label>售后原因<textarea name="reason" minLength={2} maxLength={300} rows={2} required /></label>
      <div className="store-actions">
        <button className="primary" type="submit" disabled={busy}>提交售后申请</button>
        <button className="quiet-button" type="button" onClick={() => setOpening(false)} disabled={busy}>返回</button>
      </div>
    </form> : <button className="quiet-button" type="button" onClick={() => setOpening(true)}>
      {isReturn ? '申请退货' : '申请取消并退款'}
    </button>)}
    <StoreError text={error} />
  </div>;
}

export function OrderPage({ stripe, orders, action, ask, refresh, request, updateCase }) {
  const [filter, setFilter] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [confirm, setConfirm] = useState(null);
  const visible = filter ? orders.filter(item => item.status === filter) : orders;
  async function perform(order, next) {
    setBusy(true);
    setError('');
    try { await action(order.orderNo, next); setConfirm(null); }
    catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  async function reload() {
    setError('');
    try { await refresh(); }
    catch (failure) { setError(failure.message); }
  }
  return <section className="store-page">
    <div className="store-toolbar"><h2>我的订单</h2>
      <select aria-label="筛选订单状态" value={filter} onChange={event => setFilter(event.target.value)}>
        <option value="">全部状态</option>{Object.entries(statusNames).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
      </select>
      <button className="quiet-button" type="button" onClick={reload}>刷新订单</button>
    </div>
    <StoreError text={error} />
    {!visible.length && <p className="store-empty">没有符合条件的订单。 <a href="#shop">继续购物</a></p>}
    <div className="store-stack">{visible.map(order => <OrderCard order={order} key={order.id}
      details={<CustomerAfterSale order={order} request={request} update={updateCase} />}>
      <div className="store-actions">
        {order.status === 'pending_payment' && <>
          {confirm === order.id ? <><button className="quiet-button" type="button" disabled={busy} onClick={() => perform(order, 'cancel')}>确认取消订单</button><button className="quiet-button" type="button" onClick={() => setConfirm(null)}>返回</button></>
            : <button className="quiet-button" type="button" onClick={() => setConfirm(order.id)}>取消订单</button>}
          <button className="primary" type="button" disabled={busy} onClick={() => perform(order, 'pay')}>{stripe ? 'Stripe 测试付款' : '模拟付款'}</button>
        </>}
        {order.status === 'shipped' && <button className="primary" type="button" disabled={busy} onClick={() => perform(order, 'receive')}>确认收货</button>}
        <button className="quiet-button" type="button" onClick={() => ask('查一下我的订单 ' + order.orderNo)}>问 AI</button>
      </div>
    </OrderCard>)}</div>
  </section>;
}
