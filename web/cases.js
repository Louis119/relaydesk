import { mapper } from './mapping.js'
import { $, button as btn, e, badge, modal, stamp } from './ui.js'
import { s, api, apiPath, name } from './state.js'

const rowsView = (rows) =>
  rows.length
    ? `<div class="book-rows">${rows.map((r) => `<div><small>${e(r.id.slice(2))}</small><span>${e(r.text)}</span>${badge(name(r.target), 'blue')}</div>`).join('')}</div>`
    : '<p>此版本没有导入案例。</p>'

export async function openBook() {
  const book = await api(apiPath('cases'))
  s.bookPreview = null
  const active = book.version
  modal(
    '历史案例库',
    `<form id="book">
    <div class="guide-start"><h3>让旧案例帮你发现新错误</h3>仅用于回放，不会生成待办或交接单。每批保留一份快照，新增案例后未发布的方案需要重测。</div>
    <div class="row"><b>已导入 ${book.rows.length} / 250 条</b>${active ? badge('案例集 v' + active) : ''}</div>
    ${book.rows.length ? `<details><summary>查看当前导入的案例</summary>${rowsView(book.rows)}</details>` : ''}
    <div class="row"><label class="file-choice">读取 UTF-8 CSV<input id="case-file" type="file" accept=".csv,text/csv"></label>
     ${s.pack === 'service' ? btn('caseDemo', '填入 24 条边界样例', 'layers', 'link') : ''}</div>
    <label>编号、内容、正确组<textarea id="case-text" rows="5" maxlength="300000" required placeholder="编号,内容,正确组&#10;H01,一条已复核的旧请求,${e(s.packInfo.procedures[0].label)}"></textarea></label>
    ${mapper()}<small>支持填写组名或代号　${s.packInfo.procedures.map((p) => e(p.label) + ' / ' + e(p.key)).join(' · ')}</small>
    <div class="actions end">${btn('close', '取消')}<button class="btn primary" type="submit">预览脱敏案例</button></div>
 </form>
 ${
   active
     ? `<details class="book-history"><summary>查看版本或恢复旧案例集</summary>
 ${book.history
   .map(
     (
       x,
     ) => `<section class="row"><div><b>v${x.version} · ${x.size} 条</b><small>${stamp(x.at, true)} · ${e(x.actor)}</small><p>${e(x.note)}</p></div>
 ${x.version === active ? badge('在用', 'mint') : btn('restoreBook', '预览恢复', 'refresh', 'mini', x.version)}</section>`,
   )
   .join('')}</details>`
     : ''
 }
 `,
    true,
  )
}

export async function loadBookDemo() {
  const response = await api(apiPath('case-template'), undefined, true)
  $('case-text').value = await response.text()
  $('case-text').dispatchEvent(new Event('input', { bubbles: true }))
}

export async function previewBook(restore) {
  const payload = restore ? { restore } : { csv_text: $('case-text').value }
  const preview = await api(apiPath('cases'), payload)
  s.bookPreview = { ...payload, preview_id: preview.preview_id }
  modal(
    restore ? '恢复到案例集 v' + restore : '核对历史案例',
    `<form id="confirmBook">
 <div class="row"><b>本次新增 ${preview.added} 条　${restore ? '移出 ' + preview.removed : '复用 ' + preview.reused} 条</b>${badge('确认后共 ' + preview.total + ' 条', 'blue')}</div>
 ${rowsView(preview.rows)}
 ${
   preview.changed
     ? `<p>${restore ? '按旧快照恢复并生成新版本，原来的版本仍可查看。' : '请核对脱敏内容与期望处理组。'}不改动内置样例、已收录的人工反馈和在用策略。此前尚未发布的回放需要重新评测。</p>
 <label>${restore ? '恢复理由' : '案例来源'}<input required minlength="2" maxlength="240" id="case-note" placeholder="例如，服务台历史记录抽样"></label>`
     : '<p>没有新增或移出的记录，案例集保持不变。</p>'
 }
 <div class="actions end">${btn('backBook', restore ? '返回案例库' : '返回修改', 'left')}${preview.changed ? `<button class="btn primary" type="submit">${restore ? '确认恢复' : '确认导入'}</button>` : btn('close', '完成', '', 'btn primary')}</div>
 </form>`,
    true,
  )
}

export async function commitBook() {
  if (!s.bookPreview) throw Error('请先预览。')
  const out = await api(apiPath('cases'), { ...s.bookPreview, note: $('case-note').value.trim() })
  s.bookPreview = null
  $('dialog').close()
  return out
}
