import { useState, useEffect } from 'react';
import { price, StoreError } from './storefront.jsx';

const roles = { customer: '顾客', operator: '商品运营', warehouse: '仓配', service: '售后客服', finance: '财务', admin: '管理员' };
const date = value => new Date(value).toLocaleString('zh-CN');

export function Tickets({ request, staff = false }) {
  const [data, setData] = useState({tickets: []});
  const [error, setError] = useState('');
  const path = staff ? '/admin/tickets' : '/tickets';
  async function load() {
    try { setData(await request(path)); }
    catch (failure) { setError(failure.message); }
  }
  useEffect(() => { void load(); }, [path]);
  async function send(event, suffix) {
    event.preventDefault();
    const form = event.currentTarget;
    setError('');
    try {
      await request(path + suffix, { text: new FormData(form).get('text') });
      form.reset();
      await load();
    } catch (failure) { setError(failure.message); }
  }
  function editor(suffix) {
    return <form className="store-form" onSubmit={e => send(e, suffix)}>
      <textarea name="text" placeholder={staff ? '填写回复' : '请描述需要客服协助的问题'} minLength={2} maxLength={500} required />
      <button className="primary">{staff ? '回复并完成' : '提交工单'}</button>
    </form>;
  }
  return <div className="store-stack">
    <div className="store-toolbar"><h2>客服工单</h2><button className="quiet-button" onClick={load}>刷新</button></div>
    {!staff && <p>会员成长值 {data.points || 0} · 已完成订单扣除退款后每满 1 元积 1 分</p>}
    <StoreError text={error} />
    {!staff && editor('')}
    {!data.tickets.length && <p>暂无工单</p>}
    {data.tickets.map(ticket => <article className="store-card metric" key={ticket.id}>
      <small>#{ticket.id} · {date(ticket.created)}</small>
      <p>{ticket.question}</p>
      {ticket.answer ? <p>客服回复 · {ticket.answer}</p> : staff ? editor('/' + ticket.id) : <small>待回复</small>}
    </article>)}
  </div>;
}

export function Account({ user, request, onAddress }) {
  const [register, setRegister] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  async function submit(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setError('');
    try {
      if (user) {
        await request('/address', data, 'PUT');
        onAddress(data);
        setSaved(true);
      } else {
        await request(register ? '/account/register' : '/account/login', data);
        localStorage.removeItem('dsh-order-chat.v1');
        sessionStorage.removeItem('dsh-store-admin');
        location.reload();
      }
    } catch (failure) { setError(failure.message); }
  }

  async function logout() {
    try {
      await request('/account/logout', {});
      sessionStorage.removeItem('dsh-store-admin');
      location.reload();
    } catch (failure) { setError(failure.message); }
  }

  return <section className="store-page">
    <form className="store-card store-form access-form" onSubmit={submit} onChange={() => setSaved(false)}>
      <StoreError text={error} />
      {user ? <>
        <h2>{user.login} · {roles[user.role]}</h2>
        <label>默认收件人<input name="name" defaultValue={user.address?.name} required maxLength={100} /></label>
        <label>联系电话<input type="tel" name="phone" defaultValue={user.address?.phone} required minLength={7} maxLength={22} /></label>
        <label>收货地址<textarea name="address" defaultValue={user.address?.address} required minLength={5} maxLength={250} /></label>
        {saved && <p role="status">已保存，下次结算时自动填写。</p>}
        <button className="primary">保存地址</button>
        {user.role !== 'customer' && <a href="#admin">进入运营后台</a>}
        <button className="quiet-button" type="button" onClick={logout}>退出登录</button>
      </> : <>
        <h2>{register ? '创建账号' : '账号登录'}</h2>
        <label>账号<input name="login" autoComplete="username" pattern="[A-Za-z0-9_\-]{3,32}" placeholder="3–32 位字母、数字、下划线或短横线" required /></label>
        <label>密码<input name="password" type="password" minLength={10} maxLength={128} required placeholder="至少 10 位" autoComplete={register ? 'new-password' : 'current-password'} /></label>
        <p className="muted">登录后会将当前浏览器的游客购物车和订单合并至该账号。</p>
        <button className="primary">{register ? '注册并登录' : '登录'}</button>
        <button className="quiet-button" type="button" onClick={() => setRegister(!register)}>{register ? '已有账号，去登录' : '注册账号'}</button>
      </>}
    </form>
    {user && <Tickets request={request} />}
  </section>;
}

function exportReport(entries) {
  const rows = entries.map(row => [row.order_no, row.amount, row.source, row.created].join(','));
  const csv = ['订单号,金额（分）,来源,时间 UTC', ...rows].join('\r\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff', csv], { type: 'text/csv' }));
  a.download = 'ledger.csv';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export function Management({ tab, request }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let active = true;
    request('/admin/' + tab).then(value => { if (active) setData(value); })
      .catch(failure => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [tab, version, request]);

  async function save(path, payload, method) {
    setError('');
    try {
      await request(path, payload, method);
      setVersion(v => v + 1);
    } catch (failure) { setError(failure.message); }
  }

  function issue(event) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    void save('/admin/coupons', {
      code: fields.code.toUpperCase(), minimum: Math.round(fields.minimum * 100),
      discount: Math.round(fields.discount * 100), quota: Number(fields.quota), ends: new Date(fields.ends).toISOString(),
    }, 'POST');
  }

  return <div className="store-stack">
    <StoreError text={error} />
    {data && tab === 'report' && <>
      <div className="product-grid">
        {[['测试收款', price(data.income)], ['测试退款', price(data.refunds)], ['净收款', price(data.income - data.refunds)],
          ['待发货', data.pending], ['待处理售后', data.cases]].map(([label, value]) =>
          <article className="store-card metric" key={label}><small>{label}</small><h2>{value}</h2></article>)}
      </div>
      {data.exceptions.map((item,index) => <p className="notice" key={index}>{item.order_no} · 渠道待核对 {item.state} · {price(item.amount)}</p>)}
      <div className="store-toolbar"><h2>最近 200 笔流水</h2><button className="quiet-button" onClick={() => exportReport(data.entries)}>导出 CSV</button></div>
      {data.entries.map(row => <article className="store-card store-line" key={row.reference}>
        <div><h3>{row.order_no}</h3><p>{date(row.created)} · {row.source === 'legacy' ? '历史数据' : row.source === 'stripe_test' ? 'Stripe 测试' : '模拟交易'}</p></div>
        <strong>{price(row.amount)}</strong>
      </article>)}
    </>}
    {data && tab === 'team' && <>
      <h2>账号与权限</h2>
      <p>变更权限后，该账号需要重新登录。</p>
      {data.members.map(member => <article className="store-card store-line" key={member.login}>
        <strong>{member.login}</strong>
        <select aria-label={member.login + '角色'} value={member.role} onChange={e => {
          if (confirm('确认修改 ' + member.login + ' 的角色？')) void save('/admin/team/' + member.login, {role: e.target.value}, 'PUT');
        }}>{Object.entries(roles).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select>
      </article>)}
      <h2>最近 50 次管理操作</h2>
      {data.audit.map(row => <div className="store-card store-line" key={row.id}><div>
        <strong>{row.actor} · {row.status}</strong><p>{date(row.created)} · {row.operation}</p></div></div>)}
    </>}
    {data && tab === 'coupons' && <>
      <form className="store-form store-card" onSubmit={issue}>
        <h2>创建满减券</h2>
        <label>优惠码<input name="code" pattern="[A-Za-z0-9\-]{3,40}" required /></label>
        <label>满（元）<input type="number" min="0.02" step="0.01" name="minimum" required /></label>
        <label>减（元）<input type="number" min="0.01" step="0.01" name="discount" required /></label>
        <label>可用次数<input name="quota" type="number" min="1" required /></label>
        <label>有效期至<input name="ends" type="datetime-local" required /></label>
        <button className="primary">创建优惠码</button>
      </form>
      {data.items.map(item => <article className="store-card store-line" key={item.code}><div><h3>{item.code}</h3>
        <p>满 {price(item.minimum)} 减 {price(item.discount)} · 已用 {item.used}/{item.quota} · {date(item.ends)} 截止</p></div></article>)}
    </>}
  </div>;
}
