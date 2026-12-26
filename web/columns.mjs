// Parse in the browser so unused columns never need to leave the user's device.
const fieldNames = {
  id: ['编号', '工单号', '来源编号', '请求编号', '流水号', 'ticket_id', 'ref', 'id', '单号', '外部单号'],
  text: [
    '内容',
    '请求内容',
    '问题描述',
    '需求描述',
    '详情',
    '正文',
    '描述',
    '故障描述',
    'text',
    'body',
    'description',
  ],
  title: ['标题', '摘要', '主题', '问题标题', 'subject', 'summary', 'title'],
  target: ['正确组', '处理组', '最终组别', '处理部门', '解决组', '处理团队', 'target', 'group', 'team'],
}
const canonical = {
  jobs: ['编号,内容', '工单号,内容', 'ref,text'],
  cases: ['编号,内容,正确组', 'ref,text,target'],
}

export function parseCsv(raw) {
  if (raw.length > 1000000) throw Error('文件过大，请控制在 1 MiB 以内。')
  const txt = raw.replace(/^\ufeff/, '').replaceAll(/\r\n?/g, '\n')
  const table = []
  let row = [],
    value = '',
    quoted = false,
    closed = false
  function next() {
    if (row.length >= 100) throw Error('列数过多，请先保留主要字段。')
    row.push(value.trim())
    value = ''
    closed = false
  }
  function end() {
    next()
    if (row.some(Boolean)) {
      if (table.length && table[0].length !== row.length)
        throw Error('第 ' + (table.length + 1) + ' 条记录与表头列数不同，请检查英文逗号或引号。')
      if (table.length >= 251) throw Error('每批最多 250 条数据，请先拆分文件。')
      table.push(row)
    }
    row = []
  }
  for (let i = 0; i < txt.length; i++) {
    const c = txt[i]
    if (quoted) {
      if (c !== '"') value += c
      else if (txt[i + 1] === '"') {
        value += '"'
        i++
      } else {
        quoted = false
        closed = true
      }
    } else if (c === ',') next()
    else if (c === '\n') end()
    else if (closed) throw Error('引号后只能跟英文逗号或换行，请检查文件。')
    else if (c === '"') {
      if (value) throw Error('请在字段开头使用英文双引号。')
      quoted = true
    } else value += c
  }
  if (quoted) throw Error('引号缺少结尾，请检查最后几行。')
  if (row.length || value || closed) end()
  if (table.length < 2) throw Error('请填入表头和至少一条记录。')
  const [header, ...rows] = table
  const normalized = header.map((h) => h.toLowerCase())
  if (header.some((h) => !h || h.length > 80) || new Set(normalized).size !== header.length)
    throw Error('每列需要一个不重复的表头，最长 80 个字符。')
  return { header, normalized, rows }
}

export function inspect(text, mode) {
  const table = parseCsv(text)
  const { normalized } = table
  if (normalized.length < (mode === 'cases' ? 3 : 2))
    throw Error(mode === 'cases' ? '历史案例需要编号、内容和正确组。' : '工单需要独立的编号列和内容列。')
  const fields = mode === 'cases' ? ['id', 'text', 'title', 'target'] : ['id', 'text', 'title']
  const defaults = {}
  for (const name of fields) {
    const matches = normalized
      .map((col, i) => (fieldNames[name].includes(col) ? i : -1))
      .filter((i) => i !== -1)
    defaults[name] = matches.length === 1 ? matches[0] : -1
  }
  if (defaults.text < 0 && defaults.title >= 0) {
    defaults.text = defaults.title
    defaults.title = -1
  }
  const standard = canonical[mode].some(
    (c) => normalized.length === c.split(',').length && normalized.every((v, i) => v === c.split(',')[i]),
  )
  return { ...table, fields, mode, defaults, standard }
}

const quote = (s) => (/[",\n]/.test(s) ? '"' + s.replaceAll('"', '""') + '"' : s)
export function selectColumns(table, selected) {
  const { header, rows, mode, fields } = table
  if (
    !fields.every(
      (k) =>
        Number.isInteger(selected[k]) &&
        selected[k] < header.length &&
        (selected[k] >= 0 || (k === 'title' && selected[k] === -1)),
    )
  )
    throw Error('请选择所有必填列。')
  const used = fields.map((k) => selected[k]).filter((i) => i !== -1)
  if (new Set(used).size !== used.length) throw Error('每列只用一次，请调整所选字段。')
  const { id, title, text, target } = selected
  const verified = header.indexOf('已核验')
  const out = rows.map((row, n) => {
    if (mode === 'cases' && verified >= 0 && row[verified] !== '是')
      throw Error('第 ' + (n + 1) + ' 条交接记录尚未核验，请先移除。')
    const body = [row[title], row[text]].filter(Boolean).join('\n')
    const values = mode === 'cases' ? [row[id], body, row[target]] : [row[id], body]
    if (values.some((v) => !v)) throw Error('第 ' + (n + 1) + ' 条记录缺少必填值。')
    return values
  })
  const csv = [canonical[mode][0], ...out.map((row) => row.map(quote).join(','))].join('\n')
  if (csv.length > 300000) throw Error('选中的内容超过 30 万字符，请分批导入。')
  return { csv, used: used.length, ignored: header.length - used.length, count: out.length, first: out[0] }
}
