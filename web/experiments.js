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
  modal,
  engines,
  via,
  stateBadge,
} from './ui.js'
import { s, api, apiPath, name, targets, can, ref, explain } from './state.js'
const mark = (v) =>
  v === true ? badge('可发布', 'mint') : v === false ? badge('已拦截', 'red') : badge('回放中', 'blue')
export const runLabel = (x, head) => {
  if (x.audit_of) return badge(x.passed ? '复查通过' : '复查提醒', x.passed ? 'mint' : 'amber')
  if (x.published) return badge('已发布 v' + x.published, 'mint')
  if (x.epoch !== head.epoch || x.labels_rev !== head.labels_rev) return badge('历史结果')
  return mark(x.passed)
}
const termText = (p) =>
  p.terms.map((t) => '“' + t + '”').join(' + ') +
  (p.unless?.length ? '，排除 ' + p.unless.join('、') : '') +
  ' → ' +
  name(p.target)
const label = (p, baseline) => {
  if (p.patches.length && (!baseline || JSON.stringify(p.patches) !== JSON.stringify(baseline.patches)))
    return termText(p.patches[0])
  return (
    engines[p.engine] +
    (p.engine === 'rules' ? '' : ' · ' + (p.prompt === 'context' ? '场景提示' : '标准提示'))
  )
}
const emptyActions = () =>
  btn('startCorrection', '去选一条请求', 'inbox', 'btn primary') +
  (s.info.model && can('developer') ? btn('model', '比较模型', 'compare') : '')
export async function labData() {
  const [v, r] = await Promise.all([
    api(apiPath('versions')),
    api(apiPath('jobs?kind=replay&limit=20&offset=' + s.expPage)),
  ])
  const focus =
    v.feedback.find((x) => x.job === s.focus) ||
    v.feedback.find((x) => x.target !== x.original) ||
    v.feedback[0]
  const id = s.exp || r.rows[0]?.id
  const [j, ideas] = await Promise.all([
    id ? api('jobs/' + id) : null,
    focus && can('reviewer', 'developer') ? api('jobs/' + focus.job + '/ideas').catch(() => null) : null,
  ])
  return { v, r, j, focus, ideas }
}
function trainPanel(v, focus, ideas) {
  if (!focus)
    return `<section class="panel plan-start"><div><h2>把一次人工判断变成回放案例</h2><p>复核请求时勾选「收录为回放案例」，就能在这里验证纠正条件。也可以直接比较本机模型或自定义规则。</p></div><div class="actions">${emptyActions()}</div></section>`
  const exists = (item) =>
    v.head.config.patches.some(
      (p) =>
        p.target === item.patch.target &&
        JSON.stringify(p.terms) === JSON.stringify(item.patch.terms) &&
        JSON.stringify(p.unless) === JSON.stringify(item.patch.unless),
    )
  const unused =
    ideas?.items.map((x, i) => (exists(x) ? '' : String.fromCharCode(65 + i))).filter(Boolean) || []
  return `<section class="panel experiment"><div class="experiment-intro">
 <span class="caption">本次纠正</span>
 <div class="flex"><select aria-label="已收录的人工反馈" id="focus">${v.feedback.map((f) => option(f.job, f.source_id + ' · ' + name(f.target), focus.job)).join('')}</select>${btn('trace', '轨迹', 'flow', 'link', focus.job)}</div>
 <p class="focus-quote">${e(focus.text)}</p>
 <div class="flex">${badge(name(focus.original))}${i('arrow', 16)}${badge(name(focus.target), 'mint')}</div></div>
 <div class="proposals"><div class="row"><h2>比较纠正条件</h2><small>${v.size} 条案例 · 只回放决策</small></div>
 ${
   ideas
     ? `<div class="idea-grid">${ideas.items.map(({ patch, support, conflicts }, n) => `<div class="idea"><b>${String.fromCharCode(65 + n)}</b><div><strong>${e(termText(patch))}</strong><small>${exists({ patch }) ? '已生效 · ' : ''}开发集命中 ${support + conflicts} 条，冲突 ${conflicts} 条</small></div></div>`).join('')}</div>
 <div class="row labactions"><small>只用开发集提出条件，回放另含保留集与人工反馈。</small>
 ${can('developer') ? (unused.length ? btn('runIdeas', unused.length === 2 ? '同时回放 A 和 B' : '回放方案 ' + unused[0], 'play', 'btn primary') : badge('条件已生效', 'mint')) : '请交给策略维护者执行'}</div>`
     : `<p>暂无候选，请手动建立方案。</p>`
 }</div></section>`
}
const differences = {
  changed: '发生变化',
  loss: '退化',
  win: '改善',
  wrong: '仍有错误',
  guard: '保留集',
  all: '全部',
}
const cohorts = { reference: '开发集', guard: '保留集', feedback: '人工反馈', imported: '历史导入' }
export function diffView(j, head) {
  const r = j.result
  if (!r) {
    const step = j.events.filter((e) => e.kind === 'progress').at(-1)
    return `<div class="panel waiting"><div class="row"><h2>${e(j.source_id)}</h2>${stateBadge(j.state)}</div>
  <p>${e(j.last_error || (step ? '已核对 ' + step.details.completed + ' / ' + step.details.total + ' 条。' : '交由独立工作进程处理，不会生成新的交接单。'))}</p>
  ${j.state === 'failed' && can('developer') ? btn('retryReplay', '手动重试', 'refresh', 'btn', j.id) : ''}
  ${btn('trace', '执行轨迹', 'flow', 'link', j.id)}</div>`
  }
  const superseded = j.payload.epoch !== head.epoch || j.payload.labels_rev !== head.labels_rev
  const audit = j.payload.audit_of
  const state = audit
    ? badge(r.passed ? '复查通过' : '复查提醒', r.passed ? 'mint' : 'amber')
    : j.published
      ? badge('已发布 v' + j.published, 'mint')
      : superseded
        ? badge('需重新评测', 'amber')
        : mark(r.passed)
  const byKey = {
    all: r.rows,
    changed: r.rows.filter((x) => x.after !== x.before),
    loss: r.rows.filter((x) => x.change === 'loss'),
    win: r.rows.filter((x) => x.change === 'win'),
    wrong: r.rows.filter((x) => !x.correct),
    guard: r.rows.filter((x) => x.split === 'guard'),
  }
  const key = s.filter
  const records = byKey[key],
    per = 8,
    offset = s.diffPage
  const why = audit
    ? '按这次回放时的案例集复查 v' + audit + ' → v' + j.policy + '。复查不会发布或回滚。' + r.blocks.join(' ')
    : j.published
      ? '此记录已发布为 v' + j.published + '。已审批的交接内容保持原样。'
      : !r.passed
        ? r.blocks.join(' ')
        : superseded
          ? '基准策略或人工案例已经变化。请在最新版本上重新回放。'
          : '没有原来正确、现在错误的案例。新版本只影响此后提交的请求。'
  const canRelease = !audit && !superseded && !j.published && r.passed && can('developer')
  const offer = !superseded && !j.published && can('developer') && r.proposal
  return `<section class="panel diff">
 <header class="row"><div><div class="flex"><h2>回放对照</h2>${state}</div><p>${e(j.source_id)} · ${audit ? 'v' + audit + ' → v' + j.policy : '基准 v' + j.policy} · ${e(label(r.candidate, r.baseline))}</p></div>
 <div class="actions">${btn('trace', '轨迹', 'flow', 'link', j.id)}${ico('json', '下载逐条结果', 'download', j.id)}
 ${can('developer') && !j.published && !audit ? btn('publish', '发布策略', 'branch', 'btn primary', j.id, !canRelease) : ''}</div></header>
 <div class="metric-rail"><div><span>正确案例 / ${r.before.total}</span><strong>${r.before.correct} ${i('arrow', 20)} ${r.after.correct}</strong></div><div><span>改善</span><strong class="green">+${r.wins}</strong></div><div><span>退化</span><strong class="${r.losses ? 'red-text' : ''}">${r.losses}</strong></div><div><span>实际模型调用</span><strong>${r.calls} <small>次</small></strong></div><div><span>宏平均 F1</span><strong>${r.after.macro_f1?.toFixed(3) || '—'}</strong></div></div>
 <div class="verdict ${!r.passed ? 'stop' : superseded && !j.published ? 'old' : ''}">${i(!r.passed ? 'shield' : 'info', 17)}<span>${e(why)}</span></div>
 ${offer ? `<section class="review-suggestion"><div><b>可以尝试排除 ${e(offer.edits.map((y) => y.term).join('、'))}</b><p>仅参考开发集、导入案例与人工反馈。不会从保留集提取条件，实际效果需重新回放。</p></div>${btn('refine', '按反例收窄条件', 'branch')}</section>` : ''}
 <details class="meta"><summary>查看评测口径与各组表现</summary>
 <p>对同一批输入比较一次路由判断。改善指原来分错、候选分对，退化则相反。按有标注样本的处理组计算 F1 后取平均。人工案例和开发样本用于改进，保留集用于每次验证。多轮查看保留集后，分数不能视为独立泛化效果。</p>
 <div class="flex">${Object.entries(r.cohorts)
   .map(([a, b]) => badge(cohorts[a] + ' ' + b.before + ' → ' + b.after + ' / ' + b.total))
   .join('')}</div>
 <p>模型实际调用共享同一实验内完全相同的提示及响应。异常 ${r.model_failures} 次。总耗时 ${r.elapsed_ms} ms，模型耗时 ${r.model_ms} ms。此实验不评价流程文档质量或真实处理结果。</p>
 <pre>${e(JSON.stringify({ base: r.baseline, candidate: r.candidate, groups: r.after.groups, case_digest: r.case_digest }, null, 2))}</pre></details>
 <div class="strip">${Object.entries(differences)
   .map(([k, v]) =>
     btn('diffFilter', v + ' ' + byKey[k].length, '', 'filter-tab ' + (key === k ? 'active' : ''), k),
   )
   .join('')}</div>
 <div class="diff-table"><div class="diff-row head"><span>案例 / 内容</span><span>应交给</span><span>原方案</span><span>候选方案</span><span>结果</span></div>
 ${
   records
     .slice(offset, offset + per)
     .map(
       (x) => `<details>
 <summary class="diff-row"><div><small class="mono">${e(x.split === 'feedback' ? x.id.slice(0, 10) : x.id)} · ${cohorts[x.split]}</small><p>${e(x.text)}</p></div>
 <span data-title="应交给">${e(name(x.expected))}</span><span data-title="原方案">${e(name(x.before))}</span>
 <b data-title="候选" class="${x.correct ? 'green' : 'red-text'}">${e(name(x.after))}</b>
 <div>${x.change === 'win' ? badge('改善', 'mint') : x.change === 'loss' ? badge('退化', 'red') : x.correct ? badge('正确') : badge('错误', 'amber')}${i('down', 13)}</div></summary>
 <div class="decision-evidence"><p>原方案　${explain(x.left)} · ${via(x.left.via)}</p><p>候选方案　${explain(x.right)} · ${via(x.right.via)}</p></div>
 </details>`,
     )
     .join('') || empty('这个筛选下没有案例', '可以切换到「全部」查看原始记录。')
 }</div>
 ${pg({ offset, limit: per, total: records.length }, 'diffPage')}</section>`
}
export function experiments({ v, r, j, focus, ideas }) {
  s.version = v
  s.ideas = ideas
  s.focus = focus?.job || ''
  s.exp = j?.id || ''
  s.current = j
  const actions = can('developer')
    ? btn('book', '历史案例库', 'layers') +
      btn('model', '模型对照', 'spark') +
      btn('custom', '自定义规则', 'plus', 'btn primary')
    : ''
  let grouping = r.rows.slice(0, 6)
  if (s.compareIds?.length)
    grouping = [
      ...s.compareIds.map((id) => r.rows.find((x) => x.id === id)).filter(Boolean),
      ...r.rows.filter((x) => !s.compareIds.includes(x.id)),
    ].slice(0, 6)
  const cards = grouping
    .map((x) => {
      const n = s.compareIds?.indexOf(x.id) ?? -1
      return `<button class="run-card ${x.id === s.exp ? 'selected' : ''}" data-do="experiment" data-val="${x.id}">
 <div class="row"><small>${n >= 0 ? '方案 ' + String.fromCharCode(65 + n) + ' · ' : ''}v${x.policy} · ${stamp(x.created)}</small>${x.state === 'done' ? runLabel(x, v.head) : stateBadge(x.state)}</div>
 <b>${x.audit_of ? '复查 v' + x.audit_of + ' → v' + x.policy : e(label(x.candidate, x.baseline))}</b><span>${x.state === 'done' ? '正确 ' + x.before + ' → ' + x.after + ' / ' + x.total + '　退化 ' + x.losses + ' 条' : e(x.last_error || '等待本机工作进程')}</span></button>`
    })
    .join('')
  return (
    title('回放评测', '用相同案例检查新旧策略，逐条定位改善和退化。', actions) +
    `<div class="book-banner"><span>共 ${v.size} 条　内置 ${s.packInfo.reference} · 历史导入 ${v.imported} · 人工反馈 ${v.feedback.length}</span>${can('developer') && v.head.active > 1 ? btn('audit', '复查在用策略 v' + v.head.active, 'refresh', 'link') : ''}</div>` +
    trainPanel(v, focus, ideas) +
    (j
      ? `<div class="row section-heading"><h2>最近回放 <span>${r.total}</span></h2>${btn('history', '全部回放', 'clock', 'link')}</div><div class="run-cards">${cards}</div>${diffView(j, v.head)}`
      : '')
  )
}
export function newTrial(model, refining = false) {
  const proposal = refining ? s.current.result.proposal : null
  const patch = proposal?.patch
  s.refining = refining
  const v = s.version,
    ready = !!s.info.model
  modal(
    model ? '比较模型与规则' : refining ? '按反例收窄条件' : '拟定纠正条件',
    `<form id="trial" data-model="${model ? '1' : '0'}">
 <div class="flex">${badge('基准 v' + v.head.active, 'blue')}${badge(v.size + ' 条案例')}${badge(engines[v.head.config.engine])}</div>
 ${
   model
     ? `<p>保留现有纠正条件，比较接下来的路由方法。模型仅能选择登记过的处理组。</p>
 ${ready ? `<div class="info">${i('spark')}${e(s.info.model)} · 本机推理</div>` : `<div class="warning">未配置本机模型。接入方式见「接入指南」。</div>`}
 <label>候选策略<select id="engine">${Object.entries(engines)
   .map(([k, v]) => option(k, v, s.version.head.config.engine === 'fallback' ? 'model' : 'fallback'))
   .join('')}</select></label>
 <label>模型提示<select id="prompt">${option('standard', '标准 · 按处理组关键词判断', 'standard')}${option('context', '场景 · 按处理组适用范围判断', 'standard')}</select></label>
 <small>模型回放以实际调用为准。只要出现异常或回退，这个版本就无法发布。</small>`
     : `${proposal ? `<div class="guide-start"><h3>建议核对以下反例</h3>${proposal.edits.map((v) => e('排除“' + v.term + '”　' + v.cases.slice(0, 5).join('、') + (v.cases.length > 5 ? ' 等' : ''))).join('<br>')}<p>这些词来自被误派案例的目标组词表。先核对语义，再验证所有案例。</p></div>` : ''}
 <label>同时出现这些词<input id="terms" value="${e(patch?.terms.join('，'))}" required maxlength="196" placeholder="多个条件用逗号隔开，最多四个"></label>
 <label>排除这些词，可留空<input id="unless" value="${e(patch?.unless.join('，'))}" maxlength="196" placeholder="出现任意一个就跳过此条件"></label>
 <label>交给哪个组<select id="custom-target">${targets(patch?.target || '')}</select></label>
 ${v.head.config.patches.length ? `<label class="choice"><input id="replace-first" type="checkbox" ${proposal && (proposal.remove_first || s.current.payload.audit_of) ? 'checked' : ''}><span>替换当前第一条规则<small>　${e(termText(v.head.config.patches[0]))}</small></span></label>` : ''}
 <p>按不区分大小写的子串匹配。新条件先于旧条件判断，全程只做分类回放。</p>`
 }
 <div class="actions end">${btn('close', '取消')}<button type="submit" class="btn primary" ${model && !ready ? 'disabled' : ''}>开始回放</button></div></form>`,
  )
  s.draftId = ref('LAB')
}
const words = (id) =>
  $(id)
    .value.split(/[,，]/)
    .map((x) => x.trim())
    .filter(Boolean)
export function readTrial() {
  const data =
    $('trial').dataset.model === '1'
      ? { engine: $('engine').value, prompt: $('prompt').value }
      : {
          patch: { terms: words('terms'), unless: words('unless'), target: $('custom-target').value },
          remove_first: !!$('replace-first')?.checked,
          source_job: s.refining ? s.current?.payload?.focus || '' : '',
        }
  return { ref: s.draftId, epoch: s.version.head.epoch, ...data }
}
export function releaseDialog(target) {
  const r = s.current?.result
  const rollback = !!target
  modal(
    rollback ? '切回已发布版本' : '发布候选策略',
    `<form id="release" data-version="${target || ''}"><h3>当前 v${s.version.head.active} ${i('arrow', 16)} ${rollback ? 'v' + target : '新版本 v' + (s.version.head.highest + 1)}</h3>
 <p>${rollback ? '此操作会把新提交的请求切回所选历史策略。' : e(label(r.candidate, r.baseline)) + '，改善 ' + r.wins + ' 条，退化 ' + r.losses + ' 条。'}</p>
 <div class="info">${i('info')}已入队的请求继续使用原版本，现有审批与已写入的交接单保持不变。</div>
 <label>变更说明<textarea id="reason" required minlength="2" maxlength="240" rows="3" placeholder="写明这次调整的依据"></textarea></label>
 <div class="actions end">${btn('close', '取消')}<button class="btn primary" type="submit">${rollback ? '确认回滚' : '确认发布'}</button></div></form>`,
  )
}
export function versions(v) {
  s.version = v
  return (
    title(
      '版本记录',
      '新请求在入队时绑定一个策略版本，已提交的任务沿用当时的处理方式。',
      btn('go', '进入回放评测', 'compare', 'btn primary', 'lab'),
    ) +
    `<div class="version-list">
 ${v.versions
   .map(
     (
       x,
     ) => `<article class="panel version-card"><div class="version-tag">v${x.version}</div><div class="grow">
 <div class="row"><div class="flex"><h2>${e(engines[x.config.engine])}</h2>${x.version === v.head.active ? badge('当前生效', 'mint') : badge('历史版本')}</div>
 <div class="actions">${x.experiment ? btn('experiment', '回放证据', 'compare', 'link', x.experiment) : ''}
 ${x.version < v.head.active && can('developer') ? btn('rollback', '回滚至此版', 'refresh', 'btn', x.version) : ''}</div></div>
 <p>${stamp(x.issued, true)} · ${e(x.actor)} · ${x.config.patches.length} 条纠正条件</p>
 ${x.config.model ? `<p>${e(x.config.model)} / ${x.config.prompt === 'standard' ? '标准提示' : '场景提示'}</p>` : ''}
 ${x.config.patches.map((p, n) => `<p class="patch"><b>${n + 1}</b>${e(termText(p))}</p>`).join('')}</div></article>`,
   )
   .join('')}</div>
 <h2 class="section-heading">发布与回滚</h2><div class="panel plain">${v.history.map((x) => `<article class="log"><div class="flex">${badge(x.kind === 'publish' ? '发布' : '回滚', 'blue')}<b>v${x.previous} → v${x.target}</b><time>${stamp(x.at, true)}</time></div><p>${e(x.actor)}　${e(x.reason)}</p></article>`).join('') || empty('尚无版本变更', '通过回放后，在「回放评测」中发布一次策略。')}</div>`
  )
}
