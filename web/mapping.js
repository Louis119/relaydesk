import { $, button, e, option } from './ui.js'
import { inspect, selectColumns } from './columns.mjs'
const labels = { id: '编号', title: '前置标题（可选）', text: '内容', target: '正确组' }
function read(table) {
  const selected = Object.fromEntries(table.fields.map((k) => [k, Number($('choose-' + k).value)]))
  return selectColumns(table, selected)
}
function sample(table) {
  const holder = $('sample-columns')
  try {
    const result = read(table)
    holder.innerHTML = `<b>保留 ${result.used} 列，忽略 ${result.ignored} 列</b><p>第一条 · 仅在浏览器中预览</p><div>${result.first.map((v) => `<span>${e(v.slice(0, 180))}${v.length > 180 ? '…' : ''}</span>`).join('')}</div>`
    $('apply-columns').disabled = false
  } catch (error) {
    holder.textContent = error.message
    $('apply-columns').disabled = true
  }
}
export function chooseColumns(area, mode, explicit = false) {
  const table = inspect(area.value, mode)
  if (table.standard && !explicit) return true
  const panel = $('columns')
  panel.hidden = false
  panel.innerHTML = `<div class="row"><b>对应表格中的列</b><small>${table.rows.length} 条 · ${table.header.length} 列</small></div>
    <p>只取你选中的字段。若选择标题，会在内容前加上标题和换行。应用后仍需预览确认。</p>
    <div class="column-grid">${table.fields
      .map(
        (k) => `<label>${labels[k]}<select id="choose-${k}">
    ${option(-1, k === 'title' ? '不添加标题' : '请选择一列', table.defaults[k])}
    ${table.header.map((col, i) => option(i, col, table.defaults[k])).join('')}</select></label>`,
      )
      .join('')}</div>
    <div id="sample-columns" aria-live="polite"></div>
    <div class="actions end"><button type="button" class="btn" id="clear-columns">返回原表</button>
    <button type="button" class="btn primary" id="apply-columns">应用所选列</button></div>`
  const cancel = () => {
    panel.hidden = true
    panel.replaceChildren()
  }
  for (const k of table.fields) $('choose-' + k).addEventListener('change', () => sample(table))
  $('apply-columns').addEventListener('click', () => {
    const result = read(table)
    area.value = result.csv
    cancel()
    area.dispatchEvent(new Event('input', { bubbles: true }))
    $('mapping-note').textContent =
      '已保留 ' + result.used + ' 列，忽略 ' + result.ignored + ' 列。请核对内容后预览。'
    area.focus()
  })
  $('clear-columns').addEventListener('click', () => {
    cancel()
    area.focus()
  })
  sample(table)
  panel.scrollIntoView({ block: 'nearest' })
  return false
}
export function mapper() {
  return `<div class="row map-row">${button('mapColumns', '自选列', 'grid', 'mini')}<small id="mapping-note">表头不同也可导入，只会提交选中的内容。</small></div><section id="columns" class="columns" hidden></section>`
}
export function ready(area, mode) {
  if (!$('columns').hidden) throw Error('先应用所选列，或返回原表重新选择。')
  return chooseColumns(area, mode)
}
export function resetColumns() {
  if (!$('columns')) return
  $('columns').hidden = true
  $('columns').replaceChildren()
  $('mapping-note').textContent = '表头不同也可导入，只会提交选中的内容。'
}
