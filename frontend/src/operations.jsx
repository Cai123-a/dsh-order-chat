import { useEffect, useRef, useState } from 'react';
import { afterSaleKinds, afterSaleNames, price, StoreError } from './storefront.jsx';

const movementNames = {
  initial: '初始入库', opening_balance: '升级期初库存', adjustment: '后台调整', checkout: '下单扣减',
  cancel_unpaid: '未付款取消', cancel_paid: '付款后取消', return_received: '退货验收入库',
};

export function InventoryLog({ request, products, revision }) {
  const [sku, setSku] = useState('');
  const [items, setItems] = useState([]);
  const [cursor, setCursor] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const generation = useRef(0);
  const endpoint = '/admin/inventory/movements?sku=' + encodeURIComponent(sku);

  useEffect(() => {
    const current = ++generation.current;
    setBusy(true);
    setError('');
    setItems([]);
    setCursor(null);
    request(endpoint).then(data => {
      if (current === generation.current) {
        setItems(data.items);
        setCursor(data.nextBefore);
      }
    }).catch(failure => { if (current === generation.current) setError(failure.message); })
      .finally(() => { if (current === generation.current) setBusy(false); });
    return () => { generation.current += 1; };
  }, [request, endpoint, revision]);

  async function more() {
    const current = generation.current;
    setBusy(true);
    setError('');
    try {
      const data = await request(endpoint + '&before=' + cursor);
      if (current === generation.current) {
        setItems(old => [...old, ...data.items]);
        setCursor(data.nextBefore);
      }
    } catch (failure) { if (current === generation.current) setError(failure.message); }
    finally { if (current === generation.current) setBusy(false); }
  }

  return <>
    <div className="store-toolbar"><h2>库存流水</h2><select aria-label="按商品筛选流水" value={sku}
      onChange={event => setSku(event.target.value)} disabled={busy}>
      <option value="">全部商品</option>
      {products.map(item => <option key={item.sku} value={item.sku}>{item.name} · {item.sku}</option>)}
    </select></div>
    <StoreError text={error} />
    {!busy && !items.length && !error && <p className="store-empty">暂无库存变动记录。</p>}
    <div className="store-stack">{items.map(item => <article className="store-card store-line movement-line" key={item.id}>
      <div><h3>{item.name} · {item.sku}</h3><p>{movementNames[item.reason]}{item.orderNo && ' · ' + item.orderNo}{item.caseId && ' · 售后 ' + item.caseId}</p>
        <p><time dateTime={item.createdAt}>{new Date(item.createdAt).toLocaleString('zh-CN')}</time></p></div>
      <div><strong className={item.delta > 0 ? 'positive-stock' : 'negative-stock'}>{item.delta > 0 ? '+' : ''}{item.delta} 件</strong>
        <p>{item.beforeStock} → {item.afterStock}</p></div>
    </article>)}</div>
    {cursor != null && <button className="quiet-button admin-create" type="button" disabled={busy} onClick={more}>查看更早的库存记录</button>}
  </>;
}

export function AfterSalesAdmin({ request, revision, onUpdate }) {
  const [state, setState] = useState('');
  const [cases, setCases] = useState([]);
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setError('');
    setCases([]);
    request('/admin/after-sales?state=' + state).then(data => { if (active) setCases(data.cases); })
      .catch(failure => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [request, state, revision]);

  async function review(event, entry) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    const action = editing.action;
    const data = { note: fields.note, returnAddress: fields.returnAddress };
    if (action === 'receive') data.restock = fields.restock === 'yes';
    setBusy(true);
    setError('');
    try {
      const { afterSale } = await request('/admin/after-sales/' + entry.id + '/' + action, data);
      setCases(old => old.flatMap(item => item.id !== afterSale.id ? [item]
        : (!state || state === afterSale.state) ? [afterSale] : []));
      setEditing(null);
      void onUpdate();
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  return <>
    <div className="store-toolbar"><h2>售后审核</h2>
      <select aria-label="售后状态" value={state} disabled={busy} onChange={event => { setState(event.target.value); setEditing(null); }}>
        <option value="">全部状态</option>
        {Object.entries(afterSaleNames).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
    </div>
    <StoreError text={error} />
    {!cases.length && !error && <p className="store-empty">没有符合条件的售后申请。</p>}
    <div className="store-stack">{cases.map(entry => {
      const action = editing?.id === entry.id ? editing.action : null;
      return <article className="store-card after-sale-card" key={entry.id}>
        <header><div><h3>{entry.orderNo}</h3><small>售后单 {entry.id}</small></div>
          <span className="order-state">{afterSaleNames[entry.state]}</span></header>
        <p><strong>{afterSaleKinds[entry.kind]}</strong> · {entry.reason}</p>
        {entry.note && <p>处理说明：{entry.note}</p>}
        {entry.returnAddress && <p>退货收件信息：{entry.returnAddress}</p>}
        {entry.tracking && <p>退货物流：{entry.tracking.carrier} · {entry.tracking.number}</p>}
        {entry.state === 'refunded' && <p>模拟退款 {price(entry.refundCents)} · {entry.restocked ? '已恢复库存' : '未恢复库存'}</p>}
        {action ? <form className="after-sale-form" onSubmit={event => review(event, entry)} key={action}>
          {action === 'approve' && entry.kind === 'return' && <label>退货收件信息<textarea name="returnAddress"
            placeholder="收件人、电话和地址" rows={2} minLength={5} maxLength={300} required /></label>}
          <label>{action === 'reject' ? '驳回原因' : '处理说明'}<textarea name="note" rows={2} maxLength={300} required={action === 'reject'} /></label>
          {action === 'receive' && <fieldset><legend>退回商品是否恢复库存</legend>
            <label><input type="radio" name="restock" value="yes" required /> 全部可售，恢复库存</label>
            <label><input type="radio" name="restock" value="no" required /> 不可售，保留原库存</label>
          </fieldset>}
          <div className="store-actions">
            <button className="primary" type="submit" disabled={busy}>{action === 'receive' ? '确认收货并模拟退款'
              : action === 'reject' ? '确认驳回' : entry.kind === 'cancel_paid' ? '确认取消并模拟退款' : '确认批准退货'}</button>
            <button className="quiet-button" type="button" onClick={() => setEditing(null)} disabled={busy}>返回</button>
          </div>
        </form> : <div className="store-actions">
          {entry.state === 'pending' && <>
            <button className="primary" type="button" disabled={busy} onClick={() => setEditing({ id: entry.id, action: 'approve' })}>批准</button>
            <button className="quiet-button" type="button" disabled={busy} onClick={() => setEditing({ id: entry.id, action: 'reject' })}>驳回</button>
          </>}
          {entry.state === 'in_transit' && <button className="primary" type="button" disabled={busy}
            onClick={() => setEditing({ id: entry.id, action: 'receive' })}>验收退货</button>}
        </div>}
      </article>;
    })}</div>
  </>;
}
