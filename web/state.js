import { e, option } from './ui.js'
const space = sessionStorage.getItem('rd.space') === 'mine' ? 'mine' : 'demo'
export const s = {
  space,
  pack: 'service',
  token: '',
  info: null,
  summary: null,
  page: 'queue',
  state: '',
  search: '',
  offset: 0,
  job: '',
  tab: 'detail',
  handoverPage: 0,
  exp: '',
  expPage: 0,
  filter: 'changed',
  focus: '',
  diffPage: 0,
  labTab: 'runs',
  pending: false,
  guide: true,
  expanded: false,
  version: null,
}
export function can(...roles) {
  return s.info?.role === 'owner' || roles.includes(s.info?.role)
}
export function name(key) {
  return s.packInfo?.procedures.find((p) => p.key === key)?.label || key || '待判断'
}
export function targets(selected) {
  return s.packInfo.procedures.map((r) => option(r.key, r.label, selected)).join('')
}
export const apiPath = (path) => 'packs/' + s.pack + '/' + path
export function ref(prefix = 'IN') {
  return prefix + '-' + crypto.randomUUID().slice(0, 8).toUpperCase()
}
export async function api(path, body, file = false, modelKey = '') {
  const headers = { 'X-Workspace': s.space }
  if (modelKey) {
    if (path !== 'models/test' && path !== apiPath('model-advice')) throw Error('密钥只能用于指定模型接口。')
    headers['X-Model-Key'] = modelKey
  }
  if (s.token) headers.Authorization = 'Bearer ' + s.token
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  let r
  try {
    r = await fetch('/api/' + path, {
      headers,
      method: body === undefined ? 'GET' : 'POST',
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: 'no-store',
      redirect: 'error',
      signal: AbortSignal.timeout(path === 'models/test' || path === apiPath('model-advice') ? 20000 : 15000),
    })
  } catch {
    throw Error('服务暂时没有响应。请检查 Docker 和本机端口。')
  }
  if (!r.ok) {
    const err = new Error((await r.json().catch(() => ({}))).detail || '操作未完成，请刷新后重试。')
    err.status = r.status
    throw err
  }
  return file ? r.blob() : r.json()
}
export function resetView() {
  Object.assign(s, {
    state: '',
    search: '',
    offset: 0,
    job: '',
    tab: 'detail',
    handoverPage: 0,
    exp: '',
    expPage: 0,
    filter: 'changed',
    focus: '',
    diffPage: 0,
    labTab: 'runs',
    expanded: false,
    version: null,
    summary: null,
    selected: null,
    current: null,
    ideas: null,
    compareIds: null,
    bookPreview: null,
    refining: false,
    selectedTrial: null,
  })
}
export function explain(decision) {
  if (!decision) return ''
  const cues = decision.evidence.map((c) => '“' + e(c) + '”').join('、')
  if (decision.via === 'default') return '没有命中明确线索，转入默认流程。'
  if (decision.via === 'model') return '本机模型从已登记的处理组中给出建议。'
  if (decision.via === 'patch')
    return (
      '命中修正条件 ' +
      cues +
      (decision.except_terms?.length ? '，未出现 ' + decision.except_terms.map(e).join('、') : '')
    )
  return '命中关键词 ' + cues
}
