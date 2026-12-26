import { $, icon as i, button as btn, e, badge, empty, stamp, title, modal, eventNames } from './ui.js'
import { s, api, apiPath } from './state.js'
export async function opsData() {
  const [now, record] = await Promise.all([
    api(apiPath('operations')),
    fetch('/evidence.json')
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null),
  ])
  return { now, record }
}
export function opsView({ now, record }) {
  const { nodes, stats, events, queue } = now
  const dispatch = nodes.filter((x) => x.role === 'dispatcher' && x.online).length,
    workers = nodes.filter((x) => x.role === 'worker' && x.online).length,
    evaluators = nodes.filter((x) => x.role === 'evaluator' && x.online).length
  const nodesHtml = [
    ['db', 'PostgreSQL', stats.outbox + ' 条等待投递', true],
    ['clock', '调度器', dispatch + ' 个进程在线', dispatch],
    ['layers', 'Redis Streams', queue ? '队列已连接' : '暂时不可用', queue],
    ['grid', '业务进程', workers + ' 个进程在线', workers],
    ['sheet', s.packInfo.tool, s.summary.delivered + ' 份已写入', true],
  ]
  return (
    title(
      '运行监控',
      '服务状态来自实例心跳，任务数仅统计当前业务和空间。',
      btn('refresh', '立即刷新', 'refresh'),
    ) +
    `<section class="panel infrastructure"><div class="row"><h2>任务怎么流转</h2>${badge('租约 ' + now.lease + ' 秒', 'blue')}</div>
 <div class="network">${nodesHtml.map(([ico, label, sub, ok]) => `<div class="${ok ? 'up' : 'offline'}"><span>${i(ico, 23)}</span><b>${e(label)}</b><small>${e(sub)}</small></div>`).join(i('arrow'))}</div>
 <p>请求与待投递记录一起写入数据库。队列只传任务编号和代次。工作进程申请执行权后生成处理单，复核通过再领取交接任务，最后读取回执。回放使用独立的消息流和进程。</p>
 <div class="lanes">${[
   ['业务队列', 'worker', workers, 'task'],
   ['回放队列', 'evaluator', evaluators, 'replay'],
 ]
   .map(
     ([title, role, n, key]) =>
       `<div><div class="row"><b>${title} <small>${role}</small></b>${badge(n ? n + ' 个进程在线' : '没有在线进程', n ? 'mint' : 'red')}</div><p>等待领取 <strong>${stats[key + '_ready'] || 0}</strong>　正在处理 <strong>${stats[key + '_busy'] || 0}</strong></p></div>`,
   )
   .join('')}</div>
 <div class="metric-rail">${Object.entries({
   scheduled: '延迟调度',
   waiting: '已投递待领取',
   busy: '处理中',
   dead: '已暂停',
   recovered: '复用回执',
 })
   .map(([k, v]) => `<div><span>${v}</span><strong>${stats[k]}</strong></div>`)
   .join('')}</div></section>
 <div class="twin"><div class="stack"><section class="panel plain"><div class="row"><h2>进程心跳</h2><small>最近 15 秒</small></div>
 ${
   nodes
     .filter((x) => x.online)
     .concat(nodes.filter((x) => !x.online).slice(0, 3))
     .map(
       (x) =>
         `<div class="node-row"><span class="dot ${x.online ? '' : 'off'}"></span><span><b>${x.role === 'worker' ? '业务进程' : x.role === 'evaluator' ? '回放进程' : '调度进程'}</b><small class="mono">${e(x.name)}</small></span><time>${stamp(x.seen, true)}</time></div>`,
     )
     .join('') || empty('等待进程连接')
 }</section>
 ${
   record
     ? `<section class="panel plain drill"><div class="row"><h2>写入后突然中断</h2>${badge('实验记录', 'amber')}</div>
 <p>真实子进程退出后，接手进程确认了原回执。另一场双进程实验把 ${record.load.submitted} 条合成请求各交两次，最终留下 ${record.load.distinct_receipts} 份回执。下方可逐步查看当时的数据库记录。</p>
 ${btn('drill', '查看恢复过程', 'play', 'btn soft')}</section>`
     : ''
 }</div>
 <section class="panel plain"><div class="row"><h2>最近事件</h2>${badge(events.length + ' 条')}</div><div class="ops-events">${
   events
     .slice(0, 15)
     .map(
       (x) =>
         `<button data-do="trace" data-val="${x.id}"><span class="mono">${e(x.source_id)}</span><span>${e(eventNames[x.kind] || x.kind)}</span><time>${stamp(x.at, true).split(' ').at(-1)}</time></button>`,
     )
     .join('') || empty('尚未收到请求')
 }</div></section></div>`
  )
}
export async function drill() {
  const data = await (await fetch('/evidence.json')).json()
  modal(
    '恢复演练 · 写完交接单后退出',
    `<p>这里回放开发时留下的记录，不会停止当前服务。演练租约 ${data.failure.lease_s} 秒。数据库与队列为 PostgreSQL 和 Redis。</p>
 <div class="drill-steps">${data.failure.trace
   .map(
     (
       x,
       n,
     ) => `<div><span class="order">${n + 1}</span><div><div class="row"><b>${e(x.step)}</b>${badge('清单 ' + x.delivered + ' 份', x.delivered ? 'mint' : '')}</div>
 <p>${e(x.description)}</p><small class="mono">${e(x.phase)} / ${e(x.state)} / generation = ${x.generation}</small></div></div>`,
   )
   .join('')}</div>
 <p>旧进程写回${data.failure.stale_write_blocked ? '被拒绝' : '未被拒绝'}。下游需要支持幂等编号和回执查询，这个实验只覆盖本机交接工具。</p><pre>python3 manage.py verify</pre><a class="btn soft" href="/walk.html#fault" target="_blank" rel="noopener">跟着代码看恢复过程</a>`,
    true,
  )
}
export function devView() {
  const sample = s.packInfo.inbox.at(-1)?.text || '希望确认项目是否可以参加'
  const code = `${s.info.auth ? 'import os\n' : ''}import httpx

api = httpx.Client(
    base_url="${location.origin}/api/",
    headers=${s.info.auth ? '{"Authorization": "Bearer " + os.environ["RELAY_TOKEN"]}' : '{"X-Workspace": "mine"}'},
    trust_env=False,
)
response = api.post("packs/${s.pack}/jobs", json={
    "records": [{"ref": "APP-001", "text": ${JSON.stringify(sample)}}],
    "preview": True,
})
print(response.raise_for_status().json())`
  s.sampleCode = code
  const example = sourceExample()
  return (
    title(
      '接入指南',
      '保留任务、审批和回放机制，在一个业务包里接入自己的数据和工具。',
      `<a class="btn" href="/walk.html#map" target="_blank" rel="noopener">${i('flow', 16)}交互架构图</a>${btn('go', 'API 文档', 'code', 'btn', 'docs')}${btn('go', '模型 API', 'spark', 'btn soft', 'api')}`,
    ) +
    `<div class="dev-layout"><div class="stack"><section class="panel plain"><div class="row"><h2>先让 Python 读到一条请求</h2>${btn('copy', '复制代码', 'copy', 'link')}</div>
 <p>在已安装 httpx 的环境运行。示例请求仅预览。检查结果后再将 preview 改为 False。启用令牌时，从 RELAY_TOKEN 环境变量读取个人凭证。</p>
 <pre>${e(code)}</pre><p>真实提交后，取返回的 rows[0].id 查询进度。相同来源编号重复提交相同内容会返回原任务。</p>
 <pre>GET /api/jobs/{id}
POST /api/jobs/{id}/review
GET /api/packs/${e(s.pack)}/deliveries</pre></section>
 <section class="panel plain"><h2>接入第二种输入格式</h2>
 <p>当前业务支持 ${s.packInfo.sources.map(e).join('、')}。下面是一个脱敏预览，接口只接收内容，无需连接实际邮箱或任务系统。</p>
 <pre>${e(JSON.stringify({ ...example, preview: true }, null, 2))}</pre>${btn('preview-example', '用样例预检', 'play', 'btn soft')}
 <div id="sample-response"></div></section></div>
 <div class="stack"><section class="panel plain"><h2>新增一套业务包</h2>
 <p>从现成的扩展示例开始。只加载管理员在进程启动时指定的本机模块。</p>
 <div class="dev-steps">${[
   ['接收请求', 'adapter(record) → Request', '把上游字段转成编号和原文。'],
   ['登记处理方式', 'Procedure · Pack', '指定组名、触发词、文档、操作步骤和保留案例。'],
   ['交接到自己的系统', 'lookup(item) · put(item)', '下游按 token 去重，返回能核实内容的回执。'],
   [
     '用同一批案例验收',
     'python3 manage.py verify --plugin partner',
     '在临时环境试跑新插件，停在待复核。审批与回执由随附的教务示例演练。',
   ],
 ]
   .map(
     ([t, c, p], n) =>
       `<div><span class="order">${n + 1}</span><div><b>${e(t)}</b><p>${e(p)}</p><code>${e(c)}</code></div></div>`,
   )
   .join('')}</div>
 <pre>python3 manage.py scaffold --plugin partner</pre><p>按示例修改 extensions/partner.py，在 .env 中设置 RELAY_BUNDLE=partner，再执行 python3 manage.py rebuild。</p></section>
 <section class="panel plain"><h2>后台任务的本机模型</h2><p>个人密钥请到「模型 API」测试。下面的配置只影响后台运行的本机模型。</p>
 <p>${s.info.model ? '配置模型 ' + e(s.info.model) + '。实际可用性由回放验证。' : '当前没有模型配置。'}内置规则可直接运行。模型只给出目标组，审批和执行由程序控制。</p>
 <pre>RELAY_MODEL_URL=http://host.docker.internal:19704/v1
RELAY_MODEL=Qwen3.5-0.8B-4bit</pre>
 <p>模型服务需要单独启动。修改环境后重建相关进程，再进入「回放评测」做比较。</p></section></div></div>`
  )
}
export function tour() {
  const lead = s.packInfo.example_note || '核对原文与建议。'
  modal(
    '带我走一轮',
    `<div class="guide-start"><h3>一次纠正，能不能放心复用？</h3>
 <p>用演示空间的合成请求练习。通过审批会写入「${e(s.packInfo.tool)}」，实验只做回放。</p><a class="btn soft" href="/walk.html" target="_blank" rel="noopener">${i('code', 16)} 先用源码演练走一轮</a></div>
 <div class="dev-steps">${[
   ['看建议，改派处理组', lead + '点「试着改派」，确认说明并保留回放案例。'],
   ['核对回执', '批准后等待几秒，打开「执行轨迹」找回执编号。'],
   ['同时比较两个条件', '点「用这次纠正做回放」，同时回放 A 和 B。展开一条退化记录，看看哪句话被误读。'],
   ['决定是否发布', '旧题没有退化且有改善，才能手动发布。新请求使用新版本，历史单据保持原样。'],
   ...(s.pack === 'service'
     ? [
         [
           '带上新案例再验一次',
           '在「历史案例库」填入 24 条边界样例。确认后点击「复查在用策略」，查看 3 条误派，再按反例收窄条件。',
         ],
       ]
     : []),
 ]
   .map(
     ([t, p], n) => `<div><span class="order">${n + 1}</span><div><b>${e(t)}</b><p>${e(p)}</p></div></div>`,
   )
   .join('')}</div>
 <div class="actions end">${btn('close', '先自己看')}${s.info.demo ? btn('startCorrection', '打开演示请求', 'arrow', 'btn primary') : s.info.auth ? '' : btn('demo', '切到演示空间', 'arrow', 'btn primary')}</div>`,
  )
}
function sourceExample() {
  return s.packInfo.example_source?.source
    ? s.packInfo.example_source
    : {
        source: 'form',
        records: [{ ref: 'EX-11', text: s.packInfo.inbox.at(-1)?.text || '希望确认项目是否可以参加' }],
      }
}
export async function previewAdapter() {
  const sample = sourceExample()
  const out = await api(apiPath('jobs'), { ...sample, preview: true })
  if ($('sample-response'))
    $('sample-response').innerHTML = '<pre>' + e(JSON.stringify(out, null, 2)) + '</pre>'
}
