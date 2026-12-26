const paths = {
  inbox: 'M4 4h16l2 10v5a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-5L4 4Zm-2 10h6l2 3h4l2-3h6',
  check: 'm5 12 4 4L19 6',
  sheet: 'M7 4H5a2 2 0 0 0-2 2v14h18V6a2 2 0 0 0-2-2h-2M8 2h8v5H8zM7 13l3 3 7-6',
  play: 'M4 4h16v16H4zM10 8l6 4-6 4V8Z',
  compare: 'M5 5h14l-3-3m3 3-3 3M19 19H5l3-3m-3 3 3 3M4 12h5m6 0h5',
  branch:
    'M6 7v10m0-10a2.4 2.4 0 1 1 .01 0M6 22a2.5 2.5 0 1 1 0-5 2.5 2.5 0 1 1 0 5M18 7a2.4 2.4 0 1 1 .01 0M18 7v2q0 4-5 4H9q-3 0-3 4',
  pulse: 'M2 12h5l3-9 4 18 3-9h5',
  code: 'm7 7-5 5 5 5m10-10 5 5-5 5m-3-14-4 18',
  book: 'M12 6C9 4 6 4 2 4v15c4-1 7-1 10 1 3-2 6-2 10-1V4c-4 0-7 0-10 2v14',
  headset: 'M3 15v-4a9 9 0 1 1 18 0v5a5 5 0 0 1-5 5h-4M3 11h4v6H3m18-6h-4v6h4',
  grid: 'M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z',
  down: 'm6 9 6 6 6-6',
  right: 'm9 6 6 6-6 6',
  left: 'm15 6-6 6 6 6',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3 2',
  x: 'M6 6l12 12M18 6 6 18',
  plus: 'M5 12h14M12 5v14',
  upload: 'M12 15V3M7 8l5-5 5 5M4 14v6h16v-6',
  download: 'M12 3v12M7 10l5 5 5-5M4 15v6h16v-6',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  refresh: 'M21 10a9 9 0 1 0-1.2 7M21 4v6h-6',
  search: 'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5',
  menu: 'M3 6h18M3 12h18M3 18h18',
  mail: 'M3 5h18v14H3zM3 6l9 7 9-7',
  info: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 11v5M12 8h.01',
  shield: 'm12 2 8 3v6q0 7-8 11-8-4-8-11V5Zm-4 10 3 3 5-6',
  flow: 'M3 3h7v6H3zm11 12h7v6h-7zM6 9v6q0 3 3 3h5M17 3v6m-3-3h6',
  spark: 'M11 3q-1 8-9 9 8 1 9 9 1-8 9-9-8-1-9-9ZM20 2v5m-2.5-2.5h5',
  user: 'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2',
  edit: 'M4 15v5h5L21 8l-5-5Zm9-9 5 5M14 20h7',
  copy: 'M8 8h13v13H8zM3 16V3h13',
  db: 'M20 6c0 4-16 4-16 0s16-4 16 0Zm0 0v12c0 4-16 4-16 0V6m0 6c0 4 16 4 16 0',
  layers: 'm12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5m-20 4 10 5 10-5',
  star: 'm12 2 3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1Z',
}
export const icon = (name, size = 18) =>
  `<svg width="${size}" height="${size}" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.8"><path d="${paths[name] || paths.grid}"/></svg>`
export const $ = (id) => document.getElementById(id)
export const e = (s) =>
  String(s ?? '').replace(
    /[&<>"']/g,
    (x) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[x],
  )
export const button = (action, label, ico = '', style = 'btn', value = '', disabled = false) =>
  `<button type="button" class="${style}" data-do="${action}" data-val="${e(value)}" ${disabled ? 'disabled' : ''}>${ico ? icon(ico, 16) : ''}${e(label)}</button>`
export const intButton = (action, label, ico, val = '') =>
  `<button type="button" class="icon" aria-label="${e(label)}" title="${e(label)}" data-do="${action}" data-val="${e(val)}">${icon(ico)}</button>`
export const option = (s, name, cur) =>
  `<option value="${e(s)}" ${s === cur ? 'selected' : ''}>${e(name)}</option>`
export const empty = (text, desc = '', action = '') =>
  `<section class="empty">${icon('inbox', 29)}<h3>${e(text)}</h3>${desc ? `<p>${e(desc)}</p>` : ''}${action}</section>`
export const short = (id) => id?.slice(0, 10)
export const badge = (label, k = '') => `<span class="badge ${k}">${e(label)}</span>`
export const title = (heading, desc = '', actions = '') =>
  `<div class="title"><div><h1>${e(heading)}</h1>${desc ? `<p>${e(desc)}</p>` : ''}</div><div class="actions">${actions}</div></div>`
export const stamp = (s, full = false) =>
  s
    ? new Date(s).toLocaleString('zh-CN', {
        hour12: false,
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        ...(full ? { year: 'numeric', second: '2-digit' } : {}),
      })
    : '—'
export const pg = (rows, action) =>
  rows.total > rows.limit
    ? `<div class="pager">${rows.offset + 1}–${Math.min(rows.offset + rows.limit, rows.total)} / ${rows.total}
${button(action, '上一页', 'left', 'mini', rows.offset - rows.limit, rows.offset <= 0)}
${button(action, '下一页', 'right', 'mini', rows.offset + rows.limit, rows.offset + rows.limit >= rows.total)}</div>`
    : ''
export const save = (body, name, type = 'text/plain;charset=UTF-8') => {
  const url = URL.createObjectURL(body instanceof Blob ? body : new Blob([body], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1800)
}
export const stateNames = {
  queued: '排队中',
  running: '执行中',
  review: '待复核',
  done: '已完成',
  failed: '需处理',
  cancelled: '已取消',
  rejected: '已驳回',
}
export const stateBadge = (s) =>
  badge(stateNames[s] || s, { review: 'amber', done: 'mint', running: 'blue', failed: 'red' }[s] || '')
export const routes = {
  queue: ['请求队列', 'inbox'],
  handover: ['交接清单', 'sheet'],
  lab: ['回放评测', 'compare'],
  versions: ['版本记录', 'branch'],
  monitor: ['运行监控', 'pulse'],
  api: ['模型 API', 'spark'],
  docs: ['API 文档', 'code'],
  dev: ['接入指南', 'book'],
}
export const via = (v) =>
  ({ keyword: '关键词', default: '默认流程', model: '本机模型', patch: '纠正条件' })[v] || '—'
export const engines = { rules: '规则路由', fallback: '未命中时调用模型', model: '模型优先' }
export const eventNames = {
  submitted: '请求已接收',
  claimed: '领取任务',
  classified: '给出建议',
  procedure: '读取处理流程',
  review: '生成待审单',
  approved: '审批通过',
  rejected: '已驳回',
  expired: '租约超时',
  backoff: '等待重试',
  verified: '已核对下游回执',
  evaluated: '完成逐条比较',
  progress: '回放进度',
  published: '策略发布',
  cancelled: '取消任务',
  retried: '人工重试',
  failed: '暂停处理',
}
export const roleName = {
  owner: '管理员',
  operator: '提交人',
  reviewer: '复核人',
  developer: '开发者',
  viewer: '只读访客',
}
export function modal(title, body, wide = false) {
  const dlg = $('dialog')
  dlg.className = wide ? 'wide' : ''
  dlg.innerHTML = `<div class="dialog-head"><h2 id="dlg-title">${e(title)}</h2>${intButton('close', '关闭窗口', 'x')}</div><div class="dialog-content">${body}<div id="modal-error" role="alert"></div></div>`
  if (!dlg.open) dlg.showModal()
  dlg.scrollTop = 0
}
let timer
export function toast(text, danger = false) {
  const t = $('toast')
  clearTimeout(timer)
  t.textContent = text
  t.className = 'toasts visible' + (danger ? ' danger' : '')
  timer = setTimeout(() => {
    t.className = 'toasts'
  }, 3500)
}
export function showError(err) {
  if ($('dialog')?.open && $('modal-error')) $('modal-error').textContent = err.message
  else toast(err.message, true)
}
