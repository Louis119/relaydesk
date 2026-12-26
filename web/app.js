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
  pg,
  routes,
  roleName,
  stateBadge,
  save,
  modal,
  showError,
  toast,
} from './ui.js'
import { s, api, apiPath, can, ref, resetView } from './state.js'
import {
  tasks,
  queueView,
  reviewModal,
  sop,
  compose,
  collect,
  showPreview,
  trace,
  downloadCard,
  deliveryView,
} from './tasks.js'
import {
  labData,
  experiments,
  diffView,
  newTrial,
  readTrial,
  releaseDialog,
  versions,
  runLabel,
} from './experiments.js'
import { chooseColumns, ready, resetColumns } from './mapping.js'
import { openBook, previewBook, loadBookDemo, commitBook } from './cases.js'
import { opsData, opsView, drill, devView, tour, previewAdapter } from './ops.js'

import {
  modelView,
  modelAction,
  modelConnected,
  modelReset,
  testConnection,
  sendAdvice,
  forget,
} from './models.js'
import { docsData, docsView, docsInput, docsAction } from './docs.js'

let sequence = 0,
  refreshing = false
function sidebar() {
  const groups = [
    ['服务处理', ['queue', 'handover']],
    ['策略改进', ['lab', 'versions']],
    ['平台管理', ['monitor', 'api', 'dev']],
  ]
  return `<aside class="sidebar" id="rail"><div class="brand"><img alt="" src="/mark.svg"><b>接力</b><span>RelayDesk</span>${ico('menu', '收起菜单', 'x')}</div>
 <label class="pack-select">${i(s.packInfo.icon, 19)}<select id="pack" aria-label="切换业务包">${s.info.packs.map((p) => option(p.key, p.title, s.pack)).join('')}</select>${i('down', 15)}</label>
 <nav aria-label="主导航">${groups.map(([group, items]) => `<section><h2>${group}</h2>${items.map((key) => `<button class="nav-item" data-do="go" data-val="${key}" ${s.page === key || (s.page === 'docs' && key === 'dev') ? 'aria-current="page"' : ''}>${i(routes[key][1], 19)}<span>${routes[key][0]}</span>${key === 'queue' ? '<small id="pending"></small>' : key === 'api' ? `<small id="model-indicator" ${modelConnected() ? '' : 'hidden'}>已连</small>` : ''}</button>`).join('')}</section>`).join('')}</nav>
 <div class="rail-end"><button data-do="go" data-val="monitor" class="system"><span class="dot" id="health-dot"></span><span id="health-text">正在检查服务</span>${i('right', 14)}</button>
 <div class="me"><span class="avatar">${i('user', 18)}</span><div><b>${e(s.info.name)}</b><small>${e(roleName[s.info.role])} · 本机</small></div>${s.info.auth ? ico('logout', '退出账号', 'x') : ''}</div>
 </div></aside><button class="mask" data-do="menu" aria-label="关闭菜单"></button>`
}
function shell() {
  const space = s.info.auth
    ? badge(s.space, 'blue')
    : `<div class="space-switch">${i('grid', 15)}<select id="space" aria-label="工作空间">${option('demo', '演示空间', s.space)}${option('mine', '我的空间', s.space)}</select>${i('down', 14)}</div>`
  $('app').innerHTML =
    sidebar() +
    `<div class="workspace">
 <header class="bar"><div class="breadcrumb">${ico('menu', '打开菜单', 'menu')}<span>${e(s.packInfo.title)}</span>${i('right', 14)}<b>${routes[s.page][0]}</b></div>
 <div class="actions"><button id="live" data-do="go" data-val="versions"></button>${btn('tour', '带我走一轮', 'book', 'link tour')}${space}</div></header>
 <main id="content"><div class="boot">正在读取…</div></main></div>`
  document.title = routes[s.page][0] + ' · 接力'
}
function online(ops) {
  if (!$('health-text')) return
  const workers = ops.nodes.filter((x) => x.role === 'worker' && x.online).length
  const dispatcher = ops.nodes.some((x) => x.online && x.role === 'dispatcher')
  const evaluators = ops.nodes.filter((x) => x.role === 'evaluator' && x.online).length
  const ok = ops.queue && workers && dispatcher && evaluators
  $('health-dot').className = 'dot' + (ok ? '' : ' off')
  $('health-text').textContent = !ops.queue
    ? '队列暂不可用'
    : !dispatcher
      ? '调度器未就绪'
      : !workers
        ? '等待工作进程'
        : !evaluators
          ? '回放进程离线'
          : workers + ' 业务 · ' + evaluators + ' 回放在线'
}
async function health() {
  const id = s.pack
  try {
    const data = await api(apiPath('operations'))
    if (s.pack === id) online(data)
  } catch {
    if ($('health-dot')) {
      $('health-dot').className = 'dot off'
      $('health-text').textContent = '本机连接中断'
    }
  }
}
function routePage() {
  const key = location.hash.slice(1)
  return Object.hasOwn(routes, key) ? key : 'queue'
}
async function refresh(quiet = false) {
  const run = ++sequence
  const previous = $('content')
  if (!previous) return
  const oldScroll = previous.querySelector('.mail-items')?.scrollTop || 0
  const payload = {
    queue: tasks,
    handover: () => api(apiPath('deliveries?limit=20&offset=' + s.handoverPage)),
    lab: labData,
    versions: () => api(apiPath('versions')),
    monitor: opsData,
    api: () => api('models'),
    docs: docsData,
    dev: () => null,
  }
  const view = {
    queue: queueView,
    handover: deliveryView,
    lab: experiments,
    versions,
    monitor: opsView,
    api: modelView,
    docs: docsView,
    dev: devView,
  }
  refreshing = true
  try {
    const [total, data] = await Promise.all([api(apiPath('summary')), payload[s.page]()])
    if (run !== sequence || !$('content') || s.page !== routePage()) return
    s.summary = total
    if (Object.values(total.counts).some((x) => x.queued || x.running)) soon()
    $('pending').textContent = total.counts.task.review || ''
    $('live').innerHTML = '<span class="dot"></span>策略 v' + total.active
    if (s.page === 'monitor') online(data.now)
    $('content').innerHTML = view[s.page](data)
    if (s.page === 'docs') docsAction('docs-init')
    if (s.page === 'queue') {
      const items = document.querySelector('.mail-items')
      if (items) items.scrollTop = oldScroll
    }
  } catch (err) {
    if (run !== sequence) return
    if (err.status === 401) return login()
    if (!quiet)
      $('content').innerHTML =
        `<section class="panel">${empty('没有完成请求', err.message, btn('refresh', '重新连接', 'refresh'))}</section>`
    else showError(err)
  } finally {
    if (run === sequence) refreshing = false
  }
}
async function go(key) {
  if (!Object.hasOwn(routes, key)) return
  $('dialog').close()
  if (location.hash !== '#' + key) history.pushState(null, '', '#' + key)
  s.page = key
  document.body.classList.remove('open')
  s.expanded = false
  shell()
  window.scrollTo(0, 0)
  await refresh()
  health()
}
function login() {
  forget()
  sequence++
  s.token = ''
  $('dialog').close()
  $('app').innerHTML =
    `<div class="gate"><form id="login"><div class="brand"><img alt="" src="/mark.svg">接力 <span>RelayDesk</span></div><h1>登录工作空间</h1><label>访问令牌<input type="password" id="token" autocomplete="off" required></label><button class="btn primary">继续</button><p>令牌只保存在本页内存，刷新后需重新登录。</p></form></div>`
}
async function init() {
  try {
    s.info = await api('info')
    s.space = s.info.space
    s.packInfo = s.info.packs.find((p) => p.key === s.pack) || s.info.packs[0]
    s.pack = s.packInfo.key
    resetView()
    await go(routePage())
  } catch (err) {
    if (err.status === 401) return login()
    $('app').innerHTML = empty('暂时连接不上服务', err.message, btn('reconnect', '重试', 'refresh'))
  }
}
async function switchSpace(space) {
  if (s.info.auth) return
  ++sequence
  forget()
  s.space = space
  sessionStorage.setItem('rd.space', s.space)
  history.replaceState(null, '', '#queue')
  await init()
}
async function startCorrection() {
  Object.assign(s, { state: '', offset: 0, search: '', job: '' })
  if (s.info.demo && s.packInfo.inbox.length) {
    const result = await api(apiPath('jobs?q=' + encodeURIComponent(s.packInfo.inbox[0].ref)))
    if (result.rows[0]) {
      s.job = result.rows[0].id
      const current = await api('jobs/' + s.job)
      if (current.approval?.learn) {
        s.focus = current.id
        s.exp = ''
        s.expPage = 0
        return go('lab')
      }
      if (current.state !== 'review' && can('operator', 'reviewer')) {
        compose()
        $('text').value = s.packInfo.inbox[0].text
        return
      }
    }
  }
  await go('queue')
  if (s.info.demo && s.selected) {
    s.expanded = true
    document.querySelector('.queue-grid')?.classList.add('expanded')
  }
}
async function historyDialog(offset = 0) {
  const data = await api(apiPath('jobs?kind=replay&limit=12&offset=' + offset))
  modal(
    '全部回放',
    `<div class="history">${data.rows.map((r) => `<button class="row" data-do="experiment" data-val="${r.id}"><span><b>${e(r.source_id)}</b><small>${stamp(r.created, true)} · 基准 v${r.policy}</small></span>${r.state === 'done' ? runLabel(r, s.version.head) : stateBadge(r.state)}</button>`).join('')}</div>${pg(data, 'historyPage')}`,
  )
}
async function runIdeas() {
  const { items, epoch, focus } = s.ideas
  const candidates = items.filter(
    (v) =>
      !s.version.head.config.patches.some(
        (p) =>
          p.target === v.patch.target &&
          JSON.stringify(p.terms) === JSON.stringify(v.patch.terms) &&
          JSON.stringify(p.unless) === JSON.stringify(v.patch.unless),
      ),
  )
  if (!candidates.length) throw Error('这组纠正条件已经生效。')
  const ids = Array(items.length).fill(null)
  const common = ref('CHANGE')
  for (const v of candidates) {
    const item = await api(apiPath('replays'), {
      ref: common + '-' + (items.indexOf(v) ? 'B' : 'A'),
      epoch,
      source_job: focus.id,
      patch: v.patch,
    })
    ids[items.indexOf(v)] = item.id
  }
  Object.assign(s, { compareIds: ids, exp: ids.find(Boolean), expPage: 0, filter: 'changed', diffPage: 0 })
  await refresh()
  if (innerWidth > 680) toast('回放已排队。选择方案查看逐条结果。')
}
async function action(key, val, el) {
  if (key.startsWith('model-')) return modelAction(key, val, el)
  if (key.startsWith('docs-')) return docsAction(key, val)
  switch (key) {
    case 'go':
      return go(val)
    case 'demo':
      $('dialog').close()
      return switchSpace('demo')
    case 'tour':
      return tour()
    case 'logout':
      resetView()
      return login()
    case 'reconnect':
      return init()
    case 'menu':
      return document.body.classList.toggle('open')
    case 'close':
      return $('dialog').close()
    case 'backList':
      s.expanded = false
      document.querySelector('.queue-grid').classList.remove('expanded')
      return
    case 'refresh':
      health()
      return refresh()
    case 'queuePage':
      s.offset = +val
      s.job = ''
      return refresh()
    case 'history':
      return historyDialog()
    case 'historyPage':
      return historyDialog(+val)
    case 'receiptPage':
      s.handoverPage = +val
      return refresh()
    case 'diffPage':
      s.diffPage = +val
      break
    case 'diffFilter':
      s.diffPage = 0
      s.filter = val
      break
    case 'clearSearch':
      s.search = ''
      s.offset = 0
      return refresh()
    case 'resetFilter':
      s.state = ''
      s.search = ''
      s.offset = 0
      return refresh()
    case 'state':
      s.state = val
      s.offset = 0
      s.job = ''
      return refresh()
    case 'pick':
      s.job = val
      s.expanded = true
      await refresh()
      if (innerWidth < 900) window.scrollTo(0, 0)
      return
    case 'trace':
      return trace(await api('jobs/' + val))
    case 'json':
      return save(JSON.stringify(await api('jobs/' + val), null, 2), val + '.json', 'application/json')
    case 'guideReview':
      return reviewModal(true)
    case 'approve':
      return reviewModal()
    case 'reject':
      return reviewModal(false, true)
    case 'print':
      return downloadCard(s.selected)
    case 'cancel':
    case 'retry':
    case 'retryReplay': {
      const job = key === 'retryReplay' ? s.current : s.selected
      const res = await api('jobs/' + job.id + '/' + (key === 'cancel' ? 'cancel' : 'retry'), {
        rev: job.rev,
      })
      toast(res.state === 'queued' ? '已重新进入队列' : '已取消任务')
      return refresh()
    }
    case 'deliveries':
      return go('handover')
    case 'csv':
      return compose(true)
    case 'new':
      return compose(false)
    case 'mapColumns':
      return $('csv-text')
        ? chooseColumns($('csv-text'), 'jobs', true)
        : chooseColumns($('case-text'), 'cases', true)
    case 'sampleCsv':
      $('csv-text').value = s.template
      $('csv-text').dispatchEvent(new Event('input', { bubbles: true }))
      return
    case 'fillText':
      $('text').value = val
      return
    case 'export':
      return save(await api(apiPath('export'), undefined, true), s.pack + '-交接清单.csv')
    case 'correction':
      s.focus = val
      s.exp = ''
      s.expPage = 0
      return go('lab')
    case 'startCorrection':
      return startCorrection()
    case 'book':
      return openBook()
    case 'restoreBook':
      return previewBook(+val)
    case 'backBook': {
      const draft = s.bookPreview?.csv_text
      await openBook()
      if (draft) $('case-text').value = draft
      return
    }
    case 'caseDemo':
      return loadBookDemo()
    case 'refine':
      return newTrial(false, true)
    case 'audit': {
      const job = await api(apiPath('replays'), {
        ref: ref('AUDIT'),
        epoch: s.version.head.epoch,
        audit: true,
      })
      Object.assign(s, { exp: job.id, compareIds: null, expPage: 0, filter: 'changed', diffPage: 0 })
      await refresh()
      toast('复查已提交。只验证发布前后的差异，不修改在用策略。')
      return
    }
    case 'model':
      return newTrial(true)
    case 'custom':
      return newTrial(false)
    case 'runIdeas':
      return runIdeas()
    case 'experiment': {
      $('dialog').close()
      s.exp = val
      s.diffPage = 0
      s.filter = 'changed'
      if (s.page !== 'lab') return go('lab')
      await refresh()
      document.querySelector('.diff')?.scrollIntoView({ block: 'nearest' })
      return
    }
    case 'publish':
      return releaseDialog()
    case 'rollback':
      return releaseDialog(+val)
    case 'drill':
      return drill()
    case 'preview-example':
      return previewAdapter()
    case 'copy':
      try {
        await navigator.clipboard.writeText(s.sampleCode)
        toast('代码已复制')
      } catch {
        modal('请选中复制', '<pre>' + e(s.sampleCode) + '</pre>')
      }
      return
    default:
      return
  }
  if (s.page === 'lab' && s.current?.result) {
    document.querySelector('.diff').outerHTML = diffView(s.current, s.version.head)
    if (key === 'diffPage') document.querySelector('.diff .strip')?.scrollIntoView({ block: 'start' })
  }
}
async function form(form) {
  switch (form.id) {
    case 'model-form':
      return testConnection(form)
    case 'advice-form':
      return sendAdvice(form)
    case 'login':
      s.token = $('token').value.trim()
      await init()
      if (!s.token) throw Error('令牌无效。')
      return
    case 'search':
      s.search = form.querySelector('input').value.trim()
      s.offset = 0
      s.job = ''
      return refresh()
    case 'review': {
      const j = s.selected
      const reject = form.dataset.reject === '1'
      const payload = { rev: j.rev, note: $('note').value.trim(), action: reject ? 'reject' : 'approve' }
      if (!reject) Object.assign(payload, { target: $('target').value, learn: $('learn').checked })
      await api('jobs/' + j.id + '/review', payload)
      $('dialog').close()
      if (reject) {
        toast('请求已驳回，未创建交接单。')
      } else toast('审批已记录，正在写入并核验回执。')
      const inFirstPage = s.offset === 0 && !s.search && !s.state
      s.expanded = true
      s.state = ''
      s.offset = 0
      if (!inFirstPage) s.search = j.source_id
      await refresh()
      return
    }
    case 'submit': {
      if ($('csv-text') && !ready($('csv-text'), 'jobs')) return
      const command = collect()
      if (command.csv_text !== undefined && JSON.stringify(command) !== s.preview) {
        const preview = await api(apiPath('jobs'), { ...command, preview: true })
        s.preview = JSON.stringify(command)
        showPreview(preview)
        return
      }
      const out = await api(apiPath('jobs'), command)
      $('dialog').close()
      s.state = ''
      s.offset = 0
      s.search = ''
      s.job = out.rows[0].id
      s.expanded = out.rows.length === 1
      const repeated = out.rows.filter((x) => x.duplicate).length
      if (repeated && out.rows.length === 1) s.search = out.rows[0].source_id
      await refresh()
      toast(
        '新增 ' +
          (out.rows.length - repeated) +
          ' 条' +
          (repeated ? '，复用已有任务 ' + repeated + ' 条。' : '请求。'),
      )
      return
    }
    case 'book':
      if (!ready($('case-text'), 'cases')) return
      return previewBook()
    case 'confirmBook': {
      const report = await commitBook()
      await refresh()
      toast('历史案例集已更新，共 ' + report.total + ' 条。')
      return
    }
    case 'trial': {
      const exp = await api(apiPath('replays'), readTrial())
      $('dialog').close()
      Object.assign(s, { exp: exp.id, compareIds: null, expPage: 0, filter: 'changed', diffPage: 0 })
      toast('实验已加入回放队列。')
      return refresh()
    }
    case 'release': {
      const target = +form.dataset.version
      const cmd = { epoch: s.version.head.epoch, note: $('reason').value.trim() }
      if (target) cmd.target = target
      const res = await api(target ? apiPath('rollback') : 'jobs/' + s.current.id + '/publish', cmd)
      $('dialog').close()
      toast('策略 v' + res.active + ' 已生效，新任务将使用这个版本。')
      await go('versions')
      return
    }
  }
}
async function execute(callback, el) {
  if (s.pending) return
  s.pending = true
  const release = el?.matches('button') ? el : el?.querySelector('[type="submit"]')
  if (release) release.disabled = true
  if ($('modal-error')) $('modal-error').textContent = ''
  try {
    await callback()
  } catch (err) {
    showError(err)
  } finally {
    if (release) release.disabled = false
    s.pending = false
  }
}
document.addEventListener('click', (evt) => {
  const el = evt.target.closest('[data-do]')
  if (el) {
    evt.preventDefault()
    execute(() => action(el.dataset.do, el.dataset.val, el), el)
  }
})
document.addEventListener('submit', (evt) => {
  evt.preventDefault()
  execute(() => form(evt.target), evt.target)
})
document.addEventListener('change', (evt) => {
  const t = evt.target
  execute(async () => {
    if (t.id === 'pack') {
      s.pack = t.value
      s.packInfo = s.info.packs.find((p) => p.key === s.pack)
      resetView()
      return go(['api', 'docs', 'dev'].includes(s.page) ? s.page : 'queue')
    }
    if (t.id === 'space') return switchSpace(t.value)
    if (t.id === 'target')
      $('review-sop').innerHTML = sop(
        s.packInfo.procedures.find((x) => x.key === t.value),
        true,
      )
    if (['file', 'case-file'].includes(t.id) && t.files[0]) {
      const file = t.files[0]
      if (file.size > 1024 * 1024) throw Error('文件超过 1 MiB，请分批导入。')
      const text = await file.text()
      if (text.includes('\ufffd')) throw Error('请保存为 UTF-8 CSV。')
      const area = t.id === 'case-file' ? $('case-text') : $('csv-text')
      if (area) {
        area.value = text
        area.dispatchEvent(new Event('input', { bubbles: true }))
        chooseColumns(area, t.id === 'case-file' ? 'cases' : 'jobs')
      }
    }
    if (t.id === 'other') return action('state', t.value)
    if (t.id === 'focus') {
      s.focus = t.value
      s.compareIds = null
      return refresh()
    }
  })
})
document.addEventListener('input', (evt) => {
  modelReset(evt.target)
  docsInput(evt.target)
  if (['csv-text', 'case-text'].includes(evt.target.id)) resetColumns()
  if (evt.target.closest('#submit') && s.preview) {
    s.preview = null
    $('preview').innerHTML = ''
    $('send').textContent = '重新预览'
  }
})
window.addEventListener('hashchange', () => {
  if (s.info) go(routePage())
})
window.addEventListener('keydown', (evt) => {
  if (evt.key === 'Escape') document.body.classList.remove('open')
})
let wakeTimer
function soon() {
  clearTimeout(wakeTimer)
  wakeTimer = setTimeout(wake, 470)
}
let lastProbe = 0,
  checking = false
async function tick() {
  if (
    checking ||
    refreshing ||
    s.pending ||
    !s.summary ||
    !$('content') ||
    $('dialog').open ||
    document.hidden
  )
    return
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return
  checking = true
  const seq = sequence
  try {
    const old = s.summary
    const total = await api(apiPath('summary'))
    if (seq !== sequence || s.pending || $('dialog').open) return
    const should =
      old.event !== total.event ||
      old.epoch !== total.epoch ||
      old.labels_rev !== total.labels_rev ||
      old.delivered !== total.delivered ||
      (s.page === 'queue' &&
        ['running', 'queued'].includes(s.selected?.state) &&
        s.selected?.phase === 'commit')
    const periodic = Date.now() - lastProbe > 9000
    if (
      (should && !['api', 'docs'].includes(s.page)) ||
      (periodic && s.page === 'monitor') ||
      (s.page === 'lab' &&
        ['queued', 'running'].includes(s.current?.state) &&
        !total.counts.replay.queued &&
        !total.counts.replay.running)
    )
      await refresh(true)
    if (periodic) {
      lastProbe = Date.now()
      await health()
    }
  } catch {
    if ($('health-text')) {
      $('health-text').textContent = '连接中断，重试中'
      $('health-dot').className = 'dot off'
    }
  } finally {
    checking = false
  }
}
async function wake() {
  await tick()
  const active = s.summary && Object.values(s.summary.counts).some((m) => m.queued || m.running)
  clearTimeout(wakeTimer)
  wakeTimer = setTimeout(wake, active ? 650 : 4400)
}
await init()
wake()
