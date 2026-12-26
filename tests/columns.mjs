import assert from 'node:assert/strict'
import { inspect, selectColumns, parseCsv } from '../web/columns.mjs'
const csv =
  '\ufeff工单号,联系人,标题,详情,解决组\r\nM-001,unused,提醒异常,"重复推送, 有两次\r\n请定位""故障""",技术组'
for (const mode of ['jobs', 'cases']) {
  const table = inspect(csv, mode)
  assert(!table.standard)
  const out = selectColumns(table, table.defaults)
  assert.equal(out.used, mode === 'jobs' ? 3 : 4)
  assert.equal(out.count, 1)
  assert(!out.csv.includes('unused'))
  const revisited = inspect(out.csv, mode)
  assert(revisited.standard)
  assert.equal(revisited.rows[0][0], 'M-001')
  assert.equal(revisited.rows[0][1], '提醒异常\n重复推送, 有两次\n请定位"故障"')
  assert.equal(revisited.rows[0][2], mode === 'cases' ? '技术组' : undefined)
  for (const patch of [{ id: 2 }, { text: -1 }, { title: 3 }, { text: 100 }, { title: -2 }]) {
    assert.throws(() => selectColumns(table, { ...table.defaults, ...patch }))
  }
}
for (const s of [
  'id,text\n',
  'id,id\n1,2',
  'id,text\n1,2,3',
  'id,text\n1,"bad',
  'id,text\n1,aa"',
  'id,text\n1,""z',
  'id,text\n' + '1,2\n'.repeat(251),
]) {
  assert.throws(() => parseCsv(s))
}
const manual = inspect('客户代号,内容,技术支持部门\nA-1,一条请求,技术组', 'cases')
assert.throws(() => selectColumns(manual, manual.defaults))
assert.equal(
  selectColumns(manual, { id: 0, text: 1, title: -1, target: 2 }).csv,
  '编号,内容,正确组\nA-1,一条请求,技术组',
)
const history = inspect('来源编号,请求内容,处理组,已核验\nX-1,提醒,技术组,待核查', 'cases')
assert.throws(() => selectColumns(history, history.defaults), /尚未核验/)
history.rows[0][3] = '是'
assert.equal(selectColumns(history, history.defaults).ignored, 1)
const single = inspect('id,subject\nX,请求', 'jobs')
assert.equal(single.defaults.title, -1)
assert.equal(selectColumns(single, single.defaults).first[1], '请求')
assert.throws(() => inspect('编号,内容\nA,内容', 'cases'))
assert(!inspect('"编号,内容",id\nA,1', 'jobs').standard)
console.log('表格选列通过。已覆盖工单、历史案例、回执核验、引号换行、字段白名单和格式错误。')
