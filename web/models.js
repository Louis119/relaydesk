import { $, e, icon as i, title, button as btn, badge, option, modal, toast } from './ui.js'
import { s, api, apiPath, can } from './state.js'
import { reviewModal } from './tasks.js'

// A personal connection lives only in this module. Never write it to app state,
// URL parameters, DOM attributes, storage, logs, downloaded snippets or tasks.
let session = null,
  timer,
  list = [],
  probe = '',
  preferred = '',
  generation = 0
const ttl = 15 * 60 * 1000
const allowed = () => can('operator', 'reviewer', 'developer')

export function forget() {
  generation++
  clearTimeout(timer)
  if (session) session.key = ''
  session = null
  const field = $('provider-key')
  if (field) {
    field.value = ''
    field.type = 'password'
  }
  if ($('model-indicator')) $('model-indicator').hidden = true
}
function live() {
  if (session && (session.until <= Date.now() || session.space !== s.space)) forget()
  return session
}
function indicator() {
  const dot = $('model-indicator')
  if (dot) dot.hidden = !live()
}
function expire() {
  if (!session) return
  forget()
  if ($('model-board')) redraw()
  if ($('advice-form')) $('dialog')?.close()
  toast('个人连接已到期。继续使用请重新测试。')
}
window.addEventListener('pagehide', forget)
window.addEventListener('pageshow', (evt) => {
  if (evt.persisted && $('model-board')) redraw()
})
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && session && Date.now() >= session.until) expire()
})
function provider() {
  return list.find((p) => p.id === (live()?.profile.id || preferred)) || list[0]
}
function detail(p) {
  return `<div class="address-line">${i('shield', 15)}<span>${e(p.url)}</span></div>`
}
const measured = (result) =>
  `<div class="connection-measures"><div><span>往返耗时</span><b>${e(result.latency_ms)} ms</b></div><div><span>本次用量</span><b>${result.tokens == null ? '未返回' : e(result.tokens) + ' tokens'}</b></div></div>`
function connector(p) {
  const credential = p.cloud
    ? `<div class="key-field"><div class="row"><label for="provider-key">API Key</label><a target="_blank" rel="noreferrer" href="${e(p.docs)}">服务商文档 ↗</a></div>
 <div class="secret-box"><input id="provider-key" type="password" aria-describedby="key-hint" autocapitalize="off" spellcheck="false" autocomplete="off" maxlength="256" placeholder="粘贴你的 ${e(p.id === 'qwen' ? '百炼北京地域' : 'DeepSeek')} 密钥" required>
 ${btn('model-visibility', '显示', '', 'link')}</div>
 <small id="key-hint">本机服务只将密钥转交给所选服务商。切换服务商会清空输入。</small></div>`
    : '<div class="info">使用管理员已配置的本机服务，无需填写 API Key。</div>'
  const active = live()
  if (active)
    return `<div class="verified-provider">
      <div class="row"><h2>${e(p.title)}</h2>${badge('连接成功', 'mint')}</div>
      <div class="confirmed-model">${i('spark', 21)}<strong>${e(active.model)}</strong></div>
      ${detail(p)}${measured(active.result)}
      <p>仅当前标签页可用，${new Date(active.until).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })} 到期。刷新页面、退出账号或切换空间也会清除。</p>
      <div class="actions">${btn('model-forget', p.cloud ? '清除密钥' : '断开连接', 'x')}${btn('model-change', '更换模型', 'compare', 'link')}</div></div>`
  return `<form id="model-form" autocomplete="off"><fieldset id="model-fields" ${allowed() ? '' : 'disabled'}>
   <div><div class="row"><h2>选择服务商</h2><small>${p.cloud ? '云端调用' : '本机调用'}</small></div>
   <div class="provider-tabs" role="group" aria-label="模型服务商">${list.map((x) => `<button type="button" data-do="model-provider" data-val="${e(x.id)}" aria-pressed="${x.id === p.id}">${e(x.title)}</button>`).join('')}</div>${detail(p)}</div>
   <div class="api-control"><label for="provider-model">模型名称</label><select id="provider-model">${p.models.map((x) => option(x, x, p.models[0])).join('')}</select></div>
   ${credential}
   <label class="key-choice"><input id="keep-provider" type="checkbox" checked>测试通过后，在本标签页临时使用 15 分钟</label>
   <button type="submit" id="test-connection" class="btn primary">${i('pulse', 17)}测试连接</button>
   <small>只发送固定文本「${e(probe)}」${p.cloud ? '，会调用一次模型，可能产生少量费用。' : '。'}不会发送任何工单。</small>
  </fieldset></form>${allowed() ? '' : '<p class="warning">只读身份无法调用模型。请换用提交人、复核人或开发者账号。</p>'}`
}
function resultBox(p, state = 'initial', text = '', result) {
  const busy = state === 'busy',
    error = state === 'error',
    passed = state === 'passed'
  const heading = busy ? '正在测试' : error ? '连接未通过' : passed ? '连接成功' : '等待测试'
  const message =
    text ||
    (p.cloud
      ? '选择模型并填入你自己的密钥。点击「测试连接」后才会向服务商发起请求。'
      : '点击「测试连接」确认本机模型能正常回答。')
  return `<section class="model-check ${state}"><div class="row"><h2>连接测试</h2>${badge(heading, error ? 'red' : passed ? 'mint' : busy ? 'blue' : '')}</div>
 <div class="service-path"><div>${i('grid', 23)}<b>接力</b></div><span>${i('arrow', 17)}</span><div>${i('spark', 23)}<b>${e(p.title)}</b></div></div>
 <p ${error ? 'role="alert"' : ''}>${e(message)}</p>${result ? measured(result) : ''}</section>`
}
function advisory(p, text, ticket = false) {
  return `<form id="advice-form" class="model-advice" data-job="${ticket ? e(s.selected.id) : ''}">
  <div class="row"><h2>${ticket ? '复核前征求建议' : '试分一条请求'}</h2>${badge(s.packInfo.title, 'blue')}</div>
  <label for="advice-input">${ticket ? '确认要发送的正文，可继续脱敏' : '已脱敏的请求正文'}</label>
  <textarea id="advice-input" minlength="2" maxlength="1600" rows="4" required>${e(text)}</textarea>
  <details class="model-scope"><summary>同时发送的处理组和职责（${s.packInfo.procedures.length}）</summary>${s.packInfo.procedures.map((t) => `<p><b>${e(t.label)}</b>　${e(t.scope)}</p>`).join('')}</details>
  <p>点击下方按钮会将上述正文和职责发给<b>${e(p.title)}</b>。${p.cloud ? '请先确认有权发送，本次请求可能计费。' : ''}只返回建议，保留人工审批。</p>
  <button class="btn primary" type="submit">${i('spark', 16)}${p.cloud ? '确认发送并试分' : '用本机模型试分'}</button>
  <div id="advice-answer" aria-live="polite"></div></form>`
}
function board() {
  const p = provider()
  const example = s.packInfo.inbox[0]?.text || '请帮我查一下办理流程。'
  return `<div class="connection-grid"><section class="panel plain api-panel">${connector(p)}</section>
 <section class="panel plain api-panel" id="model-result" aria-live="polite">${live() ? advisory(p, example) : resultBox(p)}</section></div>
 <section class="panel plain model-boundary"><div class="model-foot"><div>${i('shield', 19)}<div><b>密钥不落盘</b><p>不写浏览器存储、数据库、任务历史或导出文件。测试后可随时清除。</p></div></div>
 <div>${i('user', 19)}<div><b>由你逐条决定</b><p>连接后，在「请求队列」点「模型建议」，核对文字后再发送。${live() ? btn('go', '打开请求队列', 'arrow', 'link', 'queue') : ''}</p></div></div>
 <div>${i('layers', 19)}<div><b>后台策略保持独立</b><p>个人密钥不进入自动任务和批量回放。后台仍按已发布的策略执行。</p></div></div></div></section>`
}
function redraw() {
  if ($('model-board')) $('model-board').innerHTML = board()
  indicator()
}
export function modelView(data) {
  list = data.providers
  probe = data.probe
  return (
    title(
      '模型 API',
      '连接个人模型，先验证响应，再为单条请求获取处理建议。',
      btn('go', 'API 文档', 'code', 'btn', 'docs'),
    ) + `<div id="model-board">${board()}</div>`
  )
}
export async function testConnection(form) {
  const p = provider()
  const model = $('provider-model').value
  const field = $('provider-key')
  const key = field?.value.trim() || ''
  const keep = $('keep-provider').checked
  const id = ++generation
  if (p.cloud && !/^[a-zA-Z0-9._-]{12,256}$/.test(key)) {
    $('model-result').innerHTML = resultBox(
      p,
      'error',
      '请粘贴有效的 API Key，去掉 Bearer 前缀、空格和引号。',
    )
    field.focus()
    return
  }
  const holder = $('model-result')
  const fields = $('model-fields')
  fields.disabled = true
  if (field) {
    field.type = 'password'
    field.value = ''
    field.parentElement.querySelector('button').textContent = '显示'
  }
  holder.innerHTML = resultBox(p, 'busy', '正在等待 ' + model + ' 返回固定测试结果…')
  try {
    const result = await api('models/test', { provider: p.id, model }, false, key)
    if (!form.isConnected || id !== generation) return
    if (!keep) {
      holder.innerHTML = resultBox(p, 'passed', model + ' 已响应。本次仅测试，未保留连接。', result)
      return
    }
    session = { profile: p, model, key, space: s.space, until: Date.now() + ttl, result }
    timer = setTimeout(expire, ttl)
    redraw()
    toast('连接成功，可以试分一条请求。')
  } catch (err) {
    if (id === generation && form.isConnected) holder.innerHTML = resultBox(p, 'error', err.message)
  } finally {
    fields.disabled = false
  }
}
export async function sendAdvice(form) {
  const connection = live()
  if (!connection) throw Error('连接已失效，请重新测试。')
  const text = $('advice-input').value.trim()
  const out = $('advice-answer')
  const id = generation
  out.innerHTML = '<p>正在等待模型建议…</p>'
  try {
    const data = await api(
      apiPath('model-advice'),
      { provider: connection.profile.id, model: connection.model, text },
      false,
      connection.key,
    )
    if (!form.isConnected || id !== generation || text !== $('advice-input').value.trim()) return
    const q = data.procedure
    const use =
      form.dataset.job && can('reviewer') ? btn('model-use', '带入复核单', 'arrow', 'btn soft', q.target) : ''
    out.innerHTML = `<div class="advice-result"><div class="row"><h3>建议交给${e(q.label)}</h3>${badge(data.latency_ms + ' ms', 'mint')}</div><p>${e(q.doc)} · ${e(q.priority)}</p>
   <ol>${q.steps.map((step) => `<li>${e(step)}</li>`).join('')}</ol>${use}</div>`
  } catch (err) {
    if (form.isConnected && id === generation)
      out.innerHTML = `<p class="warning" role="alert">${e(err.message)}</p>`
  }
}
export function modelAction(key, value, el) {
  if (key === 'model-provider') {
    if (provider().id === value) return
    forget()
    preferred = value
    return redraw()
  }
  if (key === 'model-visibility') {
    const field = $('provider-key')
    field.type = field.type === 'password' ? 'text' : 'password'
    el.textContent = field.type === 'password' ? '显示' : '隐藏'
    return
  }
  if (key === 'model-forget' || key === 'model-change') {
    forget()
    redraw()
    return toast('个人连接已清除。')
  }
  if (key === 'model-advice') {
    if (!s.selected || s.selected.id !== value) throw Error('请重新选择工单。')
    const connection = live()
    if (!connection)
      return modal(
        '先连接个人模型',
        `<p>选择服务商并测试连接后，回来点「模型建议」。系统只会在你确认发送后提交这条请求。</p><div class="actions end">${btn('close', '取消')}${btn('go', '配置模型 API', 'arrow', 'btn primary', 'api')}</div>`,
      )
    return modal(
      '模型建议 · ' + s.selected.source_id,
      advisory(connection.profile, s.selected.payload.text, true),
      true,
    )
  }
  if (key === 'model-use') {
    if (!live() || $('advice-form')?.dataset.job !== s.selected?.id) throw Error('请重新确认工单。')
    reviewModal(false, false, value)
  }
}
export function modelReset(t) {
  if (t.id === 'advice-input' && $('advice-answer')) $('advice-answer').innerHTML = ''
  if ((t.id === 'provider-key' || t.id === 'provider-model') && $('model-result') && !live()) {
    if (!$('model-result').querySelector('.initial')) $('model-result').innerHTML = resultBox(provider())
  }
}
export function modelConnected() {
  return !!live()
}
