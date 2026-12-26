import { mapper } from './mapping.js'
import {
  $,
  icon as i,
  button as btn,
  intButton as ico,
  e,
  badge,
  option,
  empty,
  stamp,
  title,
  pg,
  stateNames,
  stateBadge,
  modal,
  via,
  eventNames,
  save,
} from './ui.js'
import { s, name, api, apiPath, targets, can, ref, explain } from './state.js'

export function eventText(ev) {
  const d = ev.details
  switch (ev.kind) {
    case 'submitted':
      return (
        '策略 v' + d.version + ' · 调度优先级 ' + d.priority + (d.delay ? ' · 延迟 ' + d.delay + ' 秒' : '')
      )
    case 'claimed':
      return (
        { plan: '生成建议', commit: '核验后交接', evaluate: '只读回放' }[d.phase] +
        ' · 第 ' +
        d.attempt +
        ' 次尝试'
      )
    case 'classified':
      return (
        name(d.target) +
        ' · ' +
        via(d.via) +
        (d.evidence.length ? ' / ' + d.evidence.join('、') : '') +
        (d.calls ? ' · ' + d.model + ' / ' + d.model_ms + ' ms' : '')
      )
    case 'procedure':
      return d.doc + ' · ' + d.edition
    case 'approved':
      return name(d.initial) + ' → ' + name(d.target) + ' · ' + (d.learn ? '已收录为案例' : '本次生效')
    case 'verified':
      return (d.recovered ? '找到已有回执，未再次写入。' : '已写入并二次读取回执。') + d.receipt
    case 'progress':
      return d.completed + ' / ' + d.total
    case 'evaluated':
      return '改善 ' + d.wins + ' 条 · 退化 ' + d.losses + ' 条'
    case 'backoff':
      return d.error + ' ' + d.delay + ' 秒后重试。'
    case 'published':
      return '版本 v' + d.version + ' · ' + d.note
    default:
      return d.note || d.error || (d.elapsed_ms != null ? '处理用时 ' + d.elapsed_ms + ' ms' : '')
  }
}
export function trace(j) {
  const code = {
    submitted: 'jobs.intake / jobs.insert',
    claimed: 'queueing.claim',
    classified: 'planner.decide',
    procedure: 'planner.procedure',
    review: 'queueing.finish',
    approved: 'jobs.review',
    verified: 'tools.commit',
    expired: 'queueing.reap',
    backoff: 'queueing.postpone',
    evaluated: 'evaluate.compare',
    published: 'releases.promote',
  }
  modal(
    j.source_id + ' · 执行轨迹',
    `<div class="flex"><span class="mono">${e(j.id)}</span>${stateBadge(j.state)}${btn('json', '下载记录', 'download', 'link', j.id)}</div>
 <p class="dim">每一条记录都来自服务端。单击任一步，查看处理函数、工作进程和记录的参数。</p>
 <ol class="events">${j.events
   .map(
     (
       ev,
     ) => `<li><details><summary><div class="row"><b>${e(eventNames[ev.kind] || ev.kind)}</b><time>${stamp(ev.at, true)}</time></div>
 <p>${e(eventText(ev))}</p></summary><p>${e(ev.actor)} · <code>${e(code[ev.kind] || 'relay')}</code></p><pre>${e(JSON.stringify(ev.details, null, 2))}</pre></details></li>`,
   )
   .join('')}</ol>`,
    true,
  )
}
function progress(j) {
  const labels = ['接收请求', '生成处理单', '人工复核', '写入交接', '核对回执']
  let n =
    j.state === 'done'
      ? 5
      : j.phase === 'commit'
        ? 3
        : j.state === 'review'
          ? 2
          : j.plan
            ? 2
            : j.state === 'running'
              ? 1
              : 0
  if (j.state === 'rejected') labels[2] = '已驳回'
  return `<div class="flow">${labels.map((k, idx) => `<div class="${idx < n ? 'complete' : idx === n ? 'current' : ''}"><span>${idx < n ? i('check', 12) : idx + 1}</span><small>${e(k)}</small></div>`).join('')}</div>`
}
export function sop(p, compact = false) {
  return `<div class="sop ${compact ? 'compact' : ''}"><div class="row"><b>${i('book', 16)} 处理流程</b><span class="doc">${e(p.doc)}</span></div>
 <ol>${p.steps.map((v, n) => `<li><span>${n + 1}</span>${e(v)}</li>`).join('')}</ol>
 <details><summary>适用范围 · ${e(p.edition || s.packInfo.revision)}</summary><p>${e(p.scope)}</p></details></div>`
}
function highlight(text, evidence) {
  const key = evidence?.[0]
  const pos = key ? text.indexOf(key) : -1
  if (pos < 0) return e(text)
  return e(text.slice(0, pos)) + '<mark>' + e(key) + '</mark>' + e(text.slice(pos + key.length))
}
const isExample = (j) =>
  s.info.demo &&
  s.packInfo.example_target &&
  j.source_id === s.packInfo.inbox[0]?.ref &&
  j.policy === 1 &&
  j.payload.text === s.packInfo.inbox[0].text
function helper(j) {
  const demo = isExample(j)
  if (!demo || !s.guide) return ''
  if (j.state === 'review' && can('reviewer')) {
    const label = e(name(s.packInfo.example_target))
    return `<div class="tip">${i('spark', 17)}<div><b>试一次纠错</b><p>${e(s.packInfo.example_note)}试着改派到${label}，再看系统如何检查这次修正。</p></div>${btn('guideReview', '试着改派', 'arrow', 'link')}</div>`
  }
  return ''
}
function body(j) {
  if (!j) return empty('选择一条请求', '在左侧点一条记录查看流程。')
  const d = j.plan?.decision,
    p = j.plan?.procedure,
    a = j.approval
  const actual = a?.action === 'approve' ? a.content : p
  const rejected = j.state === 'rejected'
  return `<div class="detail-head"><div class="flex">${btn('backList', '返回', 'left', 'mini mobile-back')}<b class="mono">${e(j.source_id)}</b>${stateBadge(j.state)}
 ${p?.priority === 'P0' ? badge('P0 紧急', 'red') : ''}</div><div class="actions model-tools">${j.state === 'review' && can('reviewer', 'operator', 'developer') ? btn('model-advice', '模型建议', 'spark', 'link', j.id) : ''}${btn('trace', '执行轨迹', 'flow', 'link', j.id)}</div></div>
 <div class="detail-body">${progress(j)}
 <section class="request"><div class="row"><span>请求原文</span><time>${stamp(j.created, true)} · ${e(j.payload.source === 'form' ? '表单' : j.payload.source)}</time></div><div class="quote">${highlight(j.payload.text, d?.evidence)}</div></section>
 ${!p && !j.last_error ? `<div class="info">${i('clock', 17)}${j.state === 'cancelled' ? '已取消，本次不生成处理单。' : j.state === 'running' ? '工作进程正在核对流程。' : '等待调度 · ' + stamp(j.due, true)}</div>` : ''}
 ${
   p
     ? `<div class="routing"><div class="route-icon">${i('layers', 21)}</div>
 <div><small>${a && actual !== p ? '已确认' : '建议处理组'}</small>
 <h2>${a && d.target !== actual.target ? `<s>${e(p.label)}</s> ${i('arrow', 16)} ` : ''}${e(actual.label)}</h2></div>
 <div class="why"><span>${explain(d)}</span><small>${e(via(d.via))} · 策略 v${j.policy}</small></div></div>
 ${j.plan.fallback ? '<p class="warning">本机模型无有效结果，已退回规则判断，需要人工复核。</p>' : ''}
 ${helper(j)}
 ${a?.note || a?.content?.note ? `<div class="review-note"><b>${rejected ? '驳回原因' : '审批说明'}</b> ${e(a.note || a.content.note)}</div>` : ''}
 ${
   j.result?.receipt
     ? `<div class="success-block"><div class="flex">${i('check')}<b>${e(s.packInfo.tool)}已核验</b></div><p>回执 ${e(j.result.receipt)}${j.result.recovered ? ' · 复用了已有回执' : ''}</p>
 ${a?.learn ? btn('correction', '用这次纠正做回放', 'compare', 'btn soft', j.id) : btn('deliveries', '查看交接清单', 'arrow', 'link')}</div>`
     : ''
 }
 ${sop(actual)}`
     : ''
 }
 ${j.last_error ? `<div class="warning">${e(j.last_error)} ${j.state === 'queued' ? '下次处理 ' + stamp(j.due, true) : ''}</div>` : ''}
 </div>
 <footer class="detail-footer"><span class="muted">${j.state === 'review' ? i('shield', 15) + ' 确认后才会写入' : '策略 v' + j.policy}</span>
 <div class="actions">
 ${j.state === 'review' && can('reviewer') ? btn('reject', '驳回', '', 'btn quiet') + btn('approve', '复核并交接', 'check', 'btn primary') : ''}
 ${j.state === 'done' ? btn('print', '保存处理单', 'download') : ''}
 ${j.state === 'queued' && j.phase === 'plan' && can('operator', 'reviewer') ? btn('cancel', '取消排队') : ''}
 ${j.state === 'failed' && can('reviewer', ...(j.phase === 'plan' ? ['operator'] : [])) ? btn('retry', '重新处理', 'refresh', 'btn primary') : ''}
 ${btn('trace', '详情', 'right', 'mini only-if-empty', j.id)}</div></footer>`
}
export async function tasks() {
  const params = new URLSearchParams({ q: s.search, state: s.state, limit: '30', offset: String(s.offset) })
  const list = await api(apiPath('jobs?' + params))
  const id = list.rows.find((v) => v.id === s.job)?.id || list.rows[0]?.id
  const j = id ? await api('jobs/' + id) : null
  return { list, j }
}
export function queueView({ list, j }) {
  s.selected = j
  s.job = j?.id || ''
  const counts = s.summary.counts.task
  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  const toolbar = can('operator', 'reviewer')
    ? btn('csv', '批量导入', 'upload') + btn('new', '新建请求', 'plus', 'btn primary')
    : ''
  return (
    title('请求队列', '', toolbar) +
    `<div class="queue-grid ${s.expanded && j ? 'expanded' : ''}">
 <section class="panel inbox"><div class="mail-filter">
 <div class="filter-top">${['', 'review', 'done'].map((key) => `<button class="filter-tab ${key === s.state ? 'active' : ''}" data-do="state" data-val="${key}">${stateNames[key] || '全部'} <small>${key ? counts[key] || 0 : total}</small></button>`).join('')}
 <select aria-label="其他状态" id="other">${option('', '更多', '')}${['queued', 'running', 'failed', 'cancelled', 'rejected'].map((v) => option(v, stateNames[v] + ' ' + (counts[v] || 0), s.state)).join('')}</select>
 </div><form id="search" class="search">${i('search', 17)}<input aria-label="搜索请求" placeholder="搜索编号或请求内容" value="${e(s.search)}" maxlength="100">${s.search ? ico('clearSearch', '清除搜索', 'x') : ''}<button aria-label="开始搜索" class="search-go" type="submit">搜索</button></form>
 </div>
 <div class="mail-items">${
   list.rows
     .map(
       (
         r,
       ) => `<button class="mail-row ${r.id === s.job ? 'selected' : ''}" data-do="pick" data-val="${e(r.id)}" aria-pressed="${r.id === s.job}">
 <div class="row"><span class="flex"><b class="mono">${e(r.source_id)}</b>${r.urgency === 'P0' ? badge('P0', 'red') : ''}</span><time>${stamp(r.created)}</time></div>
 <p>${e(r.text)}</p><div class="row"><span class="team">${i('user', 14)}${e(name(r.target || r.suggested))}</span>${stateBadge(r.state)}</div></button>`,
     )
     .join('') ||
   empty(
     '没有匹配的请求',
     s.search || s.state ? '试试清除筛选条件。' : '新建请求或从 CSV 导入。',
     s.search || s.state ? btn('resetFilter', '清除筛选', 'refresh', 'mini') : '',
   )
 }</div>${pg(list, 'queuePage')}
 </section><section class="panel job-detail">${j ? body(j) : empty('从一条请求开始', '输入请求后，工作进程会匹配流程并准备一张待复核的处理单。', toolbar)}</section></div>`
  )
}
export function reviewModal(guide = false, reject = false, advised = '') {
  const j = s.selected
  const correct = s.packInfo.example_target
  const isGuide = guide && isExample(j)
  const target = advised || (isGuide ? correct : j.plan.decision.target)
  const note = isGuide ? s.packInfo.example_note : ''
  modal(
    (reject ? '驳回' : '复核交接') + ' · ' + j.source_id,
    `<form id="review" data-reject="${reject ? '1' : '0'}">
 <blockquote>${e(j.payload.text)}</blockquote>
 ${
   reject
     ? ''
     : `<label>交给哪个组<select id="target">${targets(target)}</select></label><div id="review-sop">${sop(
         s.packInfo.procedures.find((x) => x.key === target),
         true,
       )}</div>`
 }
 <label>${reject ? '驳回原因' : '审批说明'}<textarea id="note" rows="2" maxlength="300" placeholder="${reject ? '请填写原因' : '改派时请说明理由'}" ${reject ? 'required' : ''}>${e(note)}</textarea></label>
 ${
   reject
     ? '<p>驳回后不会创建交接单。</p>'
     : `<label class="choice"><input id="learn" type="checkbox" ${isGuide ? 'checked' : ''}><span>收录为回放案例<small>以后用这次人工判断检验新策略。当前线上规则保持原样。</small></span></label>
 <p class="dim">将写入「${e(s.packInfo.tool)}」。批准后可在交接清单中核对回执。</p>`
 }
 <div class="actions end">${btn('close', '取消')}<button class="btn ${reject ? 'warn-btn' : 'primary'}" type="submit">${reject ? '确认驳回' : '批准并写入'}</button></div></form>`,
  )
}
export function compose(batch = false) {
  const sample = s.packInfo.inbox[0]?.text || '请协助核对这条服务申请。'
  const draft =
    '编号,内容\n' +
    ref('CSV') +
    ',"' +
    sample.replaceAll('"', '""') +
    '"\n' +
    ref('CSV') +
    ',"请核对资料，给出下一步建议"'
  modal(
    batch ? '批量导入请求' : '新建请求',
    `<form id="submit" data-bulk="${batch ? '1' : '0'}">
 <p class="dim">${e(s.packInfo.title)} · ${s.space === 'mine' ? '我的空间' : s.info.auth ? e(s.space) : '演示空间'}。仅使用脱敏材料，重复编号仅在内容和调度设置相同的情况下可重试。</p>
 ${
   batch
     ? `<div class="row"><label class="file-choice">${i('upload', 16)} 选择 CSV<input id="file" type="file" accept=".csv,text/csv"></label>${btn('sampleCsv', '填入示例', '', 'link')}</div>
 <label>CSV 原文<textarea rows="6" id="csv-text" maxlength="300000" placeholder="${e(draft)}" required></textarea></label>
 <p class="muted">使用 UTF-8 编码，首行填「编号,内容」，每批最多 250 条。</p>${mapper()}`
     : `<label>来源编号<input id="ref" value="${ref()}" pattern="[A-Za-z0-9][A-Za-z0-9_.\\-]{0,63}" maxlength="64" required></label>
 <label>请求内容<textarea id="text" required minlength="2" maxlength="1600" rows="4" placeholder="${e(sample)}"></textarea></label>
 <div class="flex">${btn('fillText', '试用示例', '', 'link', sample)}${s.packInfo.inbox[6] ? btn('fillText', '换个相似说法', '', 'link', s.packInfo.inbox[6].text) : ''}</div>`
 }
 <div class="two"><label>调度优先级<select id="priority">${[
   [4, '普通'],
   [8, '优先'],
   [1, '低优先级'],
 ]
   .map(([a, b]) => option(a, b, 4))
   .join('')}</select></label>
 <label>延迟执行<select id="delay">${[
   [0, '立即排队'],
   [30, '30 秒'],
   [300, '5 分钟'],
   [3600, '1 小时'],
 ]
   .map(([a, b]) => option(a, b, 0))
   .join('')}</select></label></div>
 <div id="preview"></div><div class="actions end">${btn('close', '取消')}<button class="btn primary" type="submit" id="send">${batch ? '预览数据' : '提交请求'}</button></div></form>`,
  )
  s.preview = null
  s.template = draft
}
export function collect() {
  return {
    priority: Number($('priority').value),
    delay: Number($('delay').value),
    ...($('submit').dataset.bulk === '1'
      ? { source: 'csv', csv_text: $('csv-text').value }
      : { source: 'form', records: [{ ref: $('ref').value, text: $('text').value }] }),
  }
}
export function showPreview(data) {
  $('preview').innerHTML = `<div class="preview"><b>共 ${data.rows.length} 条 · 以下展示前 5 条</b>${data.rows
    .slice(0, 5)
    .map((r) => `<p><span class="mono">${e(r.ref)}</span>　${e(r.text)}</p>`)
    .join('')}</div>`
  $('send').textContent = '确认提交 ' + data.rows.length + ' 条'
}
export function downloadCard(j) {
  const p = j.approval.content
  const content = [
    p.destination + '　' + p.source_id,
    '',
    p.text,
    '',
    p.label + ' / ' + p.priority,
    p.doc + ' · ' + p.edition,
    ...p.steps.map((x, n) => n + 1 + '. ' + x),
    '',
    '复核人　' + p.reviewer,
    '审批说明　' + (p.note || '无'),
    '版本　v' + p.policy,
    '回执　' + j.result.receipt,
    '核验时间　' + stamp(j.updated, true),
  ].join('\n')
  save(content, p.source_id + '-交接单.txt')
}
export function deliveryView(r) {
  const action = can('operator', 'reviewer')
    ? btn('export', '导出 CSV', 'download', 'btn primary', '', !r.total)
    : ''
  return (
    title(s.packInfo.tool, '共 ' + r.total + ' 份本机交接记录，点编号查看审批和回执。', action) +
    (r.total
      ? `<section class="panel"><div class="table-scroll"><table><thead><tr><th>编号 / 请求</th><th>处理组</th><th>流程</th><th>复核人</th><th>回执与时间</th><th>状态</th></tr></thead><tbody>
 ${r.rows
   .map(
     (
       x,
     ) => `<tr><td>${btn('trace', x.content.source_id, '', 'link mono', x.job)}<p class="cell-text">${e(x.content.text)}</p></td><td>${e(x.content.label)}<p>${e(x.content.priority)}</p></td>
 <td>${e(x.content.doc)}<p>策略 v${x.content.policy}</p></td><td>${e(x.content.reviewer)}</td>
 <td><span class="mono">${e(x.receipt)}</span><p>${stamp(x.at, true)}</p></td>
 <td>${x.state === 'done' ? badge('已核验', 'mint') : badge('待核验', 'amber')}</td></tr>`,
   )
   .join('')}</tbody></table></div>${pg(r, 'receiptPage')}</section>`
      : `<section class="panel">${empty('还没有交接记录', '在请求队列中批准一张处理单，工作进程将写入清单并读取回执。', btn('go', '打开请求队列', 'inbox', 'btn primary', 'queue'))}</section>`)
  )
}
