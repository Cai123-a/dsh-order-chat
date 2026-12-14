import { useEffect, useState } from 'react';
import { BookOpen, CircleAlert, FlaskConical, Plug2, Plus, Upload } from 'lucide-react';

const skillExample = [
  '---',
  'name: order-summary',
  'description: 将已确认的订单整理成给客户的简短说明。',
  '---',
  '',
  '先用订单工具核对订单号、商品和金额，再用三行中文总结。',
].join('\n');
const placeholderEnvironment = '{"SERVICE_TOKEN":"${MCP_SERVICE_TOKEN}"}';
const placeholderHeaders = '{"Authorization":"Bearer ${MCP_SERVICE_TOKEN}"}';

function InstallForm({ kind, install, close, busy }) {
  const [transport, setTransport] = useState('streamable-http');
  const [markdown, setMarkdown] = useState('');
  const [error, setError] = useState('');

  async function readSkill(event) {
    const file = event.target.files[0];
    if (!file) return;
    setError('');
    if (file.size > 144000) {
      setError('SKILL.md 文件过大。');
      return;
    }
    try {
      setMarkdown(await file.text());
    } catch {
      setError('无法读取 SKILL.md。');
    }
  }

  function submit(event) {
    event.preventDefault();
    setError('');
    if (kind === 'skill') {
      void install({ kind, markdown });
      return;
    }
    const fields = new FormData(event.currentTarget);
    const extra = fields.get('extra').trim();
    let mapping = {};
    try {
      if (extra) mapping = JSON.parse(extra);
      if (!mapping || Array.isArray(mapping) || typeof mapping !== 'object'
        || Object.values(mapping).some(value => typeof value !== 'string')) throw new TypeError();
    } catch {
      setError('请求头或环境变量须为 JSON 对象，值使用字符串。');
      return;
    }
    const config = transport === 'stdio'
      ? {
        transport,
        command: fields.get('command'),
        args: fields.get('args').split(/\r?\n/).filter(line => line.trim()),
        cwd: fields.get('cwd').trim() || undefined,
        env: mapping,
      }
      : { transport, url: fields.get('url'), headers: mapping };
    void install({ kind, name: fields.get('name'), config });
  }

  return (
    <form className="install-form" onSubmit={submit}>
      <div className="extension-section-head"><h3>{kind === 'mcp' ? '添加 MCP 服务' : '导入 Skill'}</h3></div>
      {kind === 'mcp' ? (
        <>
          <div className="extension-fields">
            <label>服务标识<input name="name" pattern={"[a-z0-9][a-z0-9_\\-]{0,31}"} placeholder="例如 inventory" required /></label>
            <label>连接方式
              <select value={transport} onChange={event => setTransport(event.target.value)}>
                <option value="streamable-http">Streamable HTTP</option>
                <option value="stdio">本地命令 · stdio</option>
              </select>
            </label>
          </div>
          {transport === 'stdio' ? (
            <>
              <label>命令<input name="command" placeholder="例如 node 或可执行文件的绝对路径" required /></label>
              <label>参数，每行一个<textarea name="args" rows={3} placeholder="例如 C:\\mcp\\server.mjs" /></label>
              <label>工作目录（可选）<input name="cwd" placeholder="绝对路径" /></label>
            </>
          ) : <label>服务地址<input name="url" type="url" placeholder="http://127.0.0.1:9000/mcp" required /></label>}
          <label>{transport === 'stdio' ? '环境变量（可选）' : '请求头（可选）'}
            <textarea key={transport} name="extra" rows={2}
              placeholder={transport === 'stdio' ? placeholderEnvironment : placeholderHeaders} />
          </label>
          <p className="field-note">用 {'${变量名}'} 引用后端环境变量。测试或启用 stdio 服务会执行配置的本地程序。</p>
        </>
      ) : (
        <>
          <div className="extension-actions">
            <label className="extension-file"><Upload size={16} /> 选择 SKILL.md<input type="file" accept=".md,text/markdown" onChange={readSkill} /></label>
            <button className="quiet-button" type="button" onClick={() => setMarkdown(skillExample)}>填入示例</button>
          </div>
          <label>SKILL.md 内容<textarea value={markdown} onChange={event => setMarkdown(event.target.value)}
            rows={9} maxLength={48000} placeholder="粘贴含 name 和 description 的完整 Markdown" required /></label>
        </>
      )}
      {error && <p className="ext-error" role="alert">{error}</p>}
      <div className="extension-actions">
        <button type="submit" className="primary" disabled={busy}>安装</button>
        <button type="button" className="quiet-button" onClick={close} disabled={busy}>取消</button>
      </div>
    </form>
  );
}

export function ExtensionCenter({ request, mode }) {
  const [kind, setKind] = useState('mcp');
  const [versions, setVersions] = useState([]);
  const [entries, setEntries] = useState(null);
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [probe, setProbe] = useState(null);
  const selected = entries?.filter(entry => entry.kind === kind) ?? [];
  const Icon = kind === 'mcp' ? Plug2 : BookOpen;

  async function load() {
    setError('');
    try {
      const data = await request('/extensions');
      setEntries(data.extensions);
      setVersions((await request('/extensions/history')).versions);
    } catch (failure) {
      setError(failure.message);
    }
  }
  useEffect(() => { void load(); }, []);

  async function change(action, operation) {
    setBusy(action);
    setError('');
    try {
      await operation();
      await load();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy('');
    }
  }

  function install(body) {
    return change('install', async () => {
      const { extension } = await request('/extensions', body);
      setEntries(previous => [...(previous ?? []), extension].sort((a, b) => a.name.localeCompare(b.name)));
      setAdding(false);
    });
  }

  function select(nextKind) {
    setKind(nextKind);
    setAdding(false);
    setRemoving(null);
    setError('');
  }

  return (
    <section className="extensions" aria-label="扩展管理">
      <div className="extensions-content">
        <div className="extension-page-head">
          <div><h1>扩展管理</h1><p>安装 MCP 服务和 Skills，为订单助手接入更多业务能力。</p></div>
          <button type="button" className="primary extension-add" onClick={() => setAdding(!adding)} disabled={Boolean(busy)}>
            <Plus size={17} /> {kind === 'mcp' ? '添加 MCP' : '导入 Skill'}
          </button>
        </div>
        {mode === 'demo' && <p className="extension-mode"><CircleAlert size={16} /> 当前为演示模式。可以管理扩展和测试 MCP，启用的扩展在 DSH 对话中使用。</p>}
        <div className="extension-tabs" aria-label="扩展类型">
          <button type="button" aria-pressed={kind === 'mcp'} onClick={() => select('mcp')} disabled={Boolean(busy)}><Plug2 size={17} /> MCP 服务</button>
          <button type="button" aria-pressed={kind === 'skill'} onClick={() => select('skill')} disabled={Boolean(busy)}><BookOpen size={17} /> Skills</button>
        </div>
        {error && <div className="notice" role="alert"><CircleAlert size={17} />
          <span>{error}</span>{entries === null && <button type="button" onClick={load}>重试</button>}
        </div>}
        <details onToggle={e => { if (e.currentTarget.open) void load(); }}>
          <summary>已卸载版本</summary>
          {!versions.length && <p>暂无备份。</p>}
          {versions.map(row => <p key={row.id}>{row.kind} · {row.name} · {new Date(row.created).toLocaleString('zh-CN')}
            <button disabled={!!busy} className="quiet-button" onClick={() => {
              if (confirm('将替换同名扩展并停用，确认恢复？')) void change('restore', () => request('/extensions/history/' + row.id, {}));
            }}>恢复并停用</button>
          </p>)}
        </details>
        {adding && <InstallForm key={kind} kind={kind} install={install} close={() => setAdding(false)} busy={Boolean(busy)} />}
        <div className="extension-list">
          {entries === null && !error && <p className="muted">正在读取扩展…</p>}
          {entries !== null && !selected.length && <div className="extension-empty"><Icon size={25} /><p>{kind === 'mcp' ? '还没有安装 MCP 服务' : '还没有安装 Skill'}</p></div>}
          {selected.map(entry => {
            const path = '/extensions/' + entry.kind + '/' + entry.name;
            return (
              <article key={entry.name} className="extension-entry">
                <div className="extension-symbol"><Icon size={19} /></div>
                <div className="extension-details">
                  <div className="extension-name"><h3>{entry.name}</h3><span className={'extension-state' + (entry.enabled ? ' enabled' : '')}>{entry.enabled ? '已启用' : '已停用'}</span></div>
                  <p>{entry.kind === 'skill' ? entry.description : (entry.transport === 'stdio' ? 'stdio · ' : 'HTTP · ') + entry.target}</p>
                  {entry.kind === 'skill' && entry.invocation.userInvocable && <small>对话中输入 /{entry.name} 调用</small>}
                </div>
                <div className="extension-actions entry-actions">
                  {entry.kind === 'mcp' && <button type="button" className="quiet-button" disabled={Boolean(busy)}
                    onClick={() => change('test-' + entry.name, async () => {
                      setProbe(null);
                      setProbe({ name: entry.name, ...await request(path + '/test', {}) });
                    })}><FlaskConical size={15} /> {busy === 'test-' + entry.name ? '测试中…' : '测试连接'}</button>}
                  <select value={entry.audience} aria-label={entry.name + ' 使用范围'} disabled={entry.enabled || Boolean(busy)}
                    onChange={event => {
                      const audience = event.target.value;
                      void change('audience', () => request(path, {enabled:false, audience}, 'PATCH'));
                    }}>
                    <option value="all">含游客</option>
                    <option value="member">仅登录用户</option>
                    <option value="staff">仅员工</option>
                  </select>
                  <button type="button" className="quiet-button" disabled={Boolean(busy)}
                    onClick={() => change('toggle-' + entry.name, async () => {
                      if (!entry.enabled && !confirm('确认按当前使用范围发布 ' + entry.name + '？')) return;
                      const { extension } = await request(path, { enabled: !entry.enabled }, 'PATCH');
                      setEntries(old => old.map(item => item.kind === extension.kind && item.name === extension.name ? extension : item));
                    })}>{entry.enabled ? '停用' : '启用'}</button>
                  <button type="button" className="quiet-button uninstallation" disabled={Boolean(busy)}
                    onClick={() => setRemoving(removing === entry.name ? null : entry.name)}>卸载</button>
                </div>
                {kind === 'mcp' && probe?.name === entry.name && (
                  <p className="probe-result" role="status">{probe.tools.length ? '连接成功 · 工具 ' + probe.tools.join('、') : '连接成功 · 此服务未公布工具'}
                    {probe.truncated && '（仅显示前 50 项）'}</p>
                )}
                {removing === entry.name && <div className="remove-extension">
                  <span>卸载 {entry.name}？</span>
                  <button className="quiet-button uninstallation" type="button" disabled={Boolean(busy)}
                    onClick={() => change('remove-' + entry.name, async () => {
                      await request(path, undefined, 'DELETE');
                      setEntries(old => old.filter(item => item.kind !== entry.kind || item.name !== entry.name));
                      if (probe?.name === entry.name) setProbe(null);
                      setRemoving(null);
                    })}>确认卸载</button>
                  <button className="quiet-button" type="button" onClick={() => setRemoving(null)}>取消</button>
                </div>}
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
