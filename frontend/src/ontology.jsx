import { useEffect, useState } from 'react';
import { ReactFlow, Background, Controls, MarkerType, applyNodeChanges } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { StoreError } from './storefront.jsx';
import './ontology.css';

const base = '/admin/ontology';
const tabs = ['关系图谱', '对象查询', '动作与规则', '版本管理'];
const topics = { sales: '销售对比', inventory: '补货建议', returns: '退货分析', marketing: '会员召回', crossSell: '交叉推荐', impact: '降价模拟' };
const actions = { stock: '调整可售库存', price: '修改售价（分）', ship: '订单发货' };
const rules = { horizon: '补货覆盖天数', inactiveDays: '召回沉默天数', spendCents: '召回消费门槛（分）', maxAdjustment: '单次库存调整上限', maxDiscount: '最大降价幅度（%）' };
const labels = { id:'编号', customer:'顾客', product:'商品', name:'名称', priceCents:'售价（分）', totalCents:'合计（分）', available:'可售', reserved:'预占', variant:'规格', active:'在售', created:'创建时间', status:'状态', order:'订单号', quantity:'数量', warehouse:'仓库', category:'分类', state:'进度', coupon:'优惠券', carrier:'承运商', number:'运单', amountCents:'金额（分）', channel:'渠道', subtotalCents:'小计（分）', refundCents:'退款（分）', kind:'类型', minimum:'门槛（分）', discount:'优惠（分）', quota:'名额', ends:'截止时间' };

function Table({ rows, fields, controls }) {
  if (!rows?.length) return <p className="muted">没有匹配的数据</p>;
  const keys = Object.keys(fields || rows[0]);
  return <div className="onto-table"><table><thead><tr>
    {keys.map(key => <th key={key}>{fields?.[key] === key ? labels[key] || key : fields?.[key] || key}</th>)}
    {controls && <th>可用动作</th>}
  </tr></thead><tbody>{rows.map((row,i) => <tr key={i}>
    {keys.map(key => <td key={key}>{typeof row[key] === 'boolean' ? (row[key] ? '是' : '否') : row[key] ?? '—'}</td>)}
    {controls && <td>{controls(row)}</td>}
  </tr>)}</tbody></table></div>;
}

function Graph({ data, model, change, selected, select, inspect }) {
  const obj = model.objects[selected];
  const makeNodes = () => Object.entries(model.objects).map(([key, value]) => ({
    id:key, position:{x:value.x,y:value.y}, sourcePosition:'right', targetPosition:'left',
    data:{ label:<><strong>{value.label}</strong><small>{key}</small></> }, deletable:false,
    className:key === selected ? 'focused' : '',
  }));
  const [nodes,setNodes] = useState(makeNodes);
  useEffect(() => setNodes(makeNodes()), [model,selected]);
  const edges = model.links.map(link => ({
    id:link.start + '-' + link.end, source:link.start, target:link.end, label:link.label,
    markerEnd:{type:MarkerType.ArrowClosed}, style:{stroke:[link.start,link.end].includes(selected) ? '#137556' : '#9eb6af'},
  }));
  function update(patch) {
    change({...model,objects:{...model.objects,[selected]:{...obj,...patch}}});
  }
  const choices = data.links.flatMap(([a,label,b,left,right]) => Object.entries(model.objects)
    .filter(([key,value]) => a === obj.source && b === value.source && !model.links.some(link => link.start === selected && link.end === key))
    .map(([key]) => ({start:selected,label,end:key,left,right})));
  function addObject(event) {
    event.preventDefault();
    const {key,label,source} = Object.fromEntries(new FormData(event.currentTarget));
    if (Object.hasOwn(model.objects,key)) return;
    const fields = Object.fromEntries(data.sources[source][2].split(' ').map(k => [k,k]));
    change({...model,objects:{...model.objects,[key]:{label,source,fields,x:0,y:420}}});
    select(key);
    event.currentTarget.reset();
  }
  return <div className="onto-grid">
    <div className="onto-map">
      <ReactFlow nodes={nodes} edges={edges} fitView minZoom={0.2} nodesConnectable={false} deleteKeyCode={null}
        onNodesChange={changes => setNodes(old => applyNodeChanges(changes,old))}
        onNodeClick={(_,node) => select(node.id)}
        onNodeDragStop={(_,node) => {
          const {x,y} = node.position;
          change({...model,objects:{...model.objects,[node.id]:{...model.objects[node.id],x:Math.round(x),y:Math.round(y)}}});
        }}>
        <Background color="#bdd1ca" gap={20} /><Controls showInteractive={false} />
      </ReactFlow>
    </div>
    <aside className="store-form onto-side">
      <select value={selected} aria-label="编辑对象" onChange={e => select(e.target.value)}>
        {Object.keys(model.objects).map(key => <option key={key}>{key}</option>)}
      </select>
      <label>对象名称<input value={obj.label} maxLength={40} onChange={e => update({label:e.target.value})} /></label>
      <small>来源 · {data.sources[obj.source][1]}</small>
      <button className="primary" onClick={inspect}>查询已发布数据</button>
      <details><summary>属性映射 · {Object.keys(obj.fields).length}</summary>
        {data.sources[obj.source][2].split(' ').map(key => <div className="onto-field" key={key}>
          <label><input type="checkbox" disabled={key === 'id'} checked={Object.hasOwn(obj.fields,key)} onChange={event => {
            const fields = {...obj.fields};
            if (event.target.checked) fields[key] = key;
            else delete fields[key];
            update({fields});
          }} />{key}</label>
          {Object.hasOwn(obj.fields,key) && <input aria-label={key+' 显示名'} value={obj.fields[key]} onChange={e => update({fields:{...obj.fields,[key]:e.target.value}})} />}
        </div>)}
      </details>
      <details open><summary>关联关系</summary>
        {model.links.map((link,i) => [link.start, link.end].includes(selected) && <div key={i}>
          <small>{link.start}.{link.left} → {link.end}.{link.right}</small>
          <div className="onto-field"><input aria-label="关系名称" value={link.label} onChange={e => change({...model,links:model.links.map(r => r === link ? {...r,label:e.target.value} : r)})} />
            <button className="quiet-button" onClick={() => change({...model,links:model.links.filter(r => r !== link)})}>移除</button></div>
        </div>)}
        {choices.length > 0 && <select value="" aria-label="添加关联" onChange={e => change({...model,links:[...model.links,choices[Number(e.target.value)]]})}>
          <option value="" disabled>添加关联</option>{choices.map((r,i) => <option key={i} value={i}>{r.label} → {r.end}</option>)}
        </select>}
      </details>
      {!Object.hasOwn(data.sources,selected) && <button className="quiet-button" onClick={() => {
        const objects = {...model.objects};
        delete objects[selected];
        select('Order');
        change({...model,objects,links:model.links.filter(r => r.start !== selected && r.end !== selected)});
      }}>删除自定义对象</button>}
      <details><summary>新建对象</summary><form className="store-form" onSubmit={addObject}>
        <input name="key" placeholder="唯一英文标识" pattern="[A-Za-z][A-Za-z0-9_]{0,39}" required />
        <input name="label" placeholder="中文名称" required />
        <label>映射来源<select name="source">{Object.keys(data.sources).map(k => <option key={k}>{k}</option>)}</select></label>
        <button className="quiet-button">添加对象</button>
      </form></details>
    </aside>
  </div>;
}

function Lookup({ run, data, start, onUpdate }) {
  const [params,setParams] = useState({object:start,field:'id',value:'',path:[]});
  const [result,setResult] = useState(null);
  const [action,setAction] = useState(null);
  const {objects,links,enabled} = data.model;
  const end = params.path.at(-1) || params.object;
  const related = links.filter(r => [r.start,r.end].includes(end));
  function update(patch) {
    setParams({...params,...patch});
    setResult(null);
    setAction(null);
  }
  async function lookup(offset=0) {
    const value = await run('/query',{...params,offset});
    if (value) setResult({...value,offset});
  }
  useEffect(() => { void lookup(); }, []);
  async function execute(event) {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.currentTarget));
    const {row,key} = action;
    const body = {version:data.active};
    if (key === 'ship') body.tracking = form;
    else {
      body.expected = key === 'stock' ? row.available : row.priceCents;
      body.value = Number(form.value);
    }
    if (!confirm('确认对 ' + row.id + ' 执行「' + actions[key] + '」？')) return;
    if (await run('/action/'+key+'/'+encodeURIComponent(row.id),body)) {
      setAction(null);
      await lookup(result.offset);
      void onUpdate();
    }
  }
  function tools(row) {
    const source = objects[result.object]?.source;
    const key = {SKU:'price',Inventory:'stock',Order:'ship'}[source];
    if (!enabled.includes(key) || (key === 'ship' && row.status !== 'paid') ||
      (key === 'price' && row.priceCents == null) || (key === 'stock' && row.available == null)) return '—';
    return <button className="quiet-button" onClick={() => setAction({key,row})}>{actions[key]}</button>;
  }
  return <>
    <form className="store-toolbar" onSubmit={e => {e.preventDefault(); void lookup();}}>
      <select aria-label="起点" value={params.object} onChange={e => update({object:e.target.value,field:'id',path:[],value:''})}>
        {Object.entries(objects).map(([k,o]) => <option key={k} value={k}>{o.label} · {k}</option>)}
      </select>
      <select aria-label="筛选字段" value={params.field} onChange={e => update({field:e.target.value})}>
        {Object.keys(objects[params.object].fields).map(k => <option key={k}>{k}</option>)}
      </select>
      <input placeholder="精确匹配，留空查全部" value={params.value} onChange={e => update({value:e.target.value})} />
      <button className="primary">查询</button>
    </form>
    <div className="store-actions">
      <strong>{[params.object,...params.path].join(' → ')}</strong>
      {params.path.length < 4 && <select value="" aria-label="沿关系查询" onChange={e => update({path:[...params.path,e.target.value]})}>
        <option disabled value="">继续关联</option>{related.map((r,i) => {
          const next = r.start === end ? r.end : r.start;
          return <option key={i} value={next}>{r.label} · {next}</option>;
        })}
      </select>}
      {!!params.path.length && <button className="quiet-button" onClick={() => update({path:params.path.slice(0,-1)})}>退一步</button>}
    </div>
    {action && <form className="store-toolbar" onSubmit={execute}>
      <strong>{action.row.id} · {actions[action.key]}</strong>
      {action.key === 'ship' ? <><input name="carrier" placeholder="承运商" required /><input name="number" placeholder="运单号" required /></>
        : <input key={action.key} name="value" type="number" placeholder="新数值" min={action.key === 'price' ? 1 : 0} required />}
      <button className="primary">确认执行</button><button type="button" className="quiet-button" onClick={() => setAction(null)}>取消</button>
    </form>}
    {result && <>
      <Table rows={result.items} fields={result.fields} controls={tools} />
      <div className="store-actions"><span>共 {result.total} 条</span>
        <button className="quiet-button" disabled={!result.offset} onClick={() => lookup(result.offset-25)}>上一页</button>
        <button className="quiet-button" disabled={result.offset+25>=result.total} onClick={() => lookup(result.offset+25)}>下一页</button>
      </div>
    </>}
  </>;
}

export function Analytics({ request, mode, products, navigate }) {
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const [topic,setTopic] = useState('inventory');
  const [result,setResult] = useState(null);
  async function submit(event, ask) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    if (data.percent) data.percent = Number(data.percent);
    setBusy(true);
    setError('');
    setResult(null);
    try {
      setResult(await request(base + (ask ? '/assistant' : '/report'), ask ? data : {...data,topic}));
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }
  return <section className="store-card ontology">
    <StoreError text={error} />
    {busy && <p role="status">正在分析…</p>}
    <fieldset disabled={busy}>
    <h3>经营助手 · {mode === 'dsh' ? 'DeepSeek Harness' : '本地规则演示'}</h3>
    <form className="store-toolbar" onSubmit={e => submit(e,true)}>
      <input className="onto-question" name="question" required minLength={2} maxLength={1000} placeholder="例如，哪些商品需要补货？或 KB-01 降价 10% 有什么影响？" />
      <button className="primary">提问</button>
    </form>
    <form className="store-toolbar" onSubmit={e => submit(e,false)}>
      <select aria-label="分析主题" value={topic} onChange={e => {setTopic(e.target.value);setResult(null);}}>
        {Object.entries(topics).map(([k,v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      {['impact','crossSell'].includes(topic) && <select name="sku" aria-label="商品">{products.map(p => <option key={p.sku} value={p.sku}>{p.sku} · {p.name}</option>)}</select>}
      {topic === 'impact' && <label>降幅 <input type="number" name="percent" min="1" max="95" defaultValue="10" required /> %</label>}
      {topic === 'crossSell' && <select name="target" aria-label="推荐商品" defaultValue={products[1]?.sku}>{products.map(p => <option key={p.sku} value={p.sku}>{p.sku} · {p.name}</option>)}</select>}
      <button className="quiet-button">运行分析</button>
    </form>
    {result && ['marketing','crossSell'].includes(topic) && <button className="quiet-button" onClick={() => navigate('coupons')}>前往创建优惠券</button>}
    {result && <><p className="onto-answer">{result.summary}</p>{!!result.rows.length && <Table rows={result.rows} />}</>}
    </fieldset>
  </section>;
}

export function Ontology({ request, onUpdate, navigate }) {
  const [data,setData] = useState(null);
  const [model,change] = useState(null);
  const [selected,select] = useState('Order');
  const [tab,setTab] = useState(tabs[0]);
  const [error,setError] = useState('');
  const [message,info] = useState('');
  const [busy,setBusy] = useState(false);
  async function run(path,payload) {
    setBusy(true);
    setError('');
    info('');
    try { return await request(base+path,payload); }
    catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  async function load() {
    const next = await run('');
    if (next) {
      setData(next);
      change(next.model);
      select('Order');
    }
  }
  useEffect(() => { void load(); }, []);
  if (!data) return <StoreError text={error} />;
  const dirty = model !== data.model;
  const body = {model,base:data.active};
  async function publish() {
    if (!confirm('发布新版本？新的查询和动作将使用此配置。')) return;
    const saved = await run('/publish',body);
    if (saved) {
      await load();
      info('已发布 v'+saved.version);
    }
  }
  async function restore(id) {
    if (dirty && !confirm('覆盖未发布修改？')) return;
    const version = await run('?version='+id);
    if (version) {
      change(version.model);
      select('Order');
      setTab(tabs[0]);
      info('已载入 v'+id+'，发布后生效');
    }
  }
  return <section className="store-card ontology">
    <div className="store-toolbar">
      <h2>业务本体 <small>v{data.active} · {Object.keys(model.objects).length} 个对象 · {model.links.length} 条关系</small></h2>
      {dirty && <button className="quiet-button" onClick={load}>放弃修改</button>}
      <button className="quiet-button" disabled={busy} onClick={async () => {if (await run('/validate',body)) info('模型校验通过');}}>校验模型</button>
      <button className="primary" disabled={!dirty || busy} onClick={publish}>发布版本</button>
    </div>
    <div className="onto-tabs">{tabs.map(label => <button key={label} aria-pressed={tab === label} onClick={() => setTab(label)}>{label}</button>)}</div>
    <StoreError text={error} />
    {busy && <p role="status">处理中…</p>}
    {message && <p role="status">{message}</p>}
    {dirty && <p className="muted">有未发布修改。查询和分析使用已发布版本 v{data.active}。</p>}
    <fieldset disabled={busy}>
      {tab === tabs[0] && <Graph {...{data,model,change,selected,select}} inspect={() => setTab(tabs[1])} />}
      {tab === tabs[1] && <Lookup key={data.active} data={data} run={run} start={Object.hasOwn(data.model.objects,selected) ? selected : 'Order'} onUpdate={onUpdate} />}
      {tab === tabs[2] && <div className="product-grid">
        <div className="store-form"><h3>本体动作 · 管理员确认</h3>
          {Object.entries(actions).map(([key,value]) => <label className="store-checkbox" key={key}>
            <input type="checkbox" checked={model.enabled.includes(key)} onChange={e => change({...model,enabled:e.target.checked ? [...model.enabled,key] : model.enabled.filter(k => k !== key)})}/>{value}
          </label>)}
          <p>在对象查询中选择 Inventory、SKU 或待发货 Order 执行。发货时校验付款状态和取消申请。</p>
        </div>
        <div className="store-form"><h3>分析与动作限制</h3>
          {Object.entries(rules).map(([key,title]) => <label key={key}>{title}
            <input type="number" min="1" value={model.rules[key]} onChange={e => change({...model,rules:{...model.rules,[key]:Number(e.target.value)}})}/>
          </label>)}
        </div>
      </div>}
      {tab === tabs[2] && <><h3>商城业务动作</h3><Table rows={data.actions} controls={row =>
        row.tab.startsWith('#') ? <a href={row.tab}>前往办理</a> : <button className="quiet-button" onClick={() => navigate(row.tab)}>前往办理</button>}
        fields={{object:'对象',name:'动作',condition:'执行条件',role:'办理人'}} /></>}
      {tab === tabs[3] && <div className="store-stack">
        {[...data.versions,{id:0,actor:'内置模型'}].map(row => <div className="store-line" key={row.id}>
          <div><strong>v{row.id} · {row.actor}</strong><p>{row.created && new Date(row.created).toLocaleString('zh-CN')}</p></div>
          <button className="quiet-button" onClick={() => restore(row.id)}>载入为草稿</button>
        </div>)}
      </div>}
    </fieldset>
  </section>;
}
