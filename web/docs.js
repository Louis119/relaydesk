import { $, e, badge, button as btn, title, icon as i, toast, modal } from './ui.js'
import { s, api, apiPath, can } from './state.js'

export async function docsData() {
  const response = await fetch('/openapi.json', { cache: 'no-store' })
  if (!response.ok) throw Error('暂时无法读取接口定义。')
  return response.json()
}
const href = () => location.origin + '/api/' + apiPath('preview')
const codeFor = (kind) => {
  const text = $('api-sample').value.trim()
  const body = JSON.stringify({ text })
  if (kind === 'python') {
    const auth = s.info.auth
      ? '"Authorization": "Bearer " + os.environ["RELAY_TOKEN"]'
      : '"X-Workspace": "' + s.space + '"'
    return `import json${s.info.auth ? '\nimport os' : ''}
import urllib.request

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
req = urllib.request.Request(
    "${href()}",
    data=json.dumps({"text": ${JSON.stringify(text)}}).encode("utf-8"),
    headers={"Content-Type": "application/json",
             ${auth}},
)
with opener.open(req, timeout=15) as r:
    print(json.load(r)["procedure"])`
  }
  const header = s.info.auth
    ? '"Authorization: Bearer ${RELAY_TOKEN:?请先设置个人令牌}"'
    : "'X-Workspace: " + s.space + "'"
  return `curl --noproxy '*' -sS '${href()}' \\
  -H 'Content-Type: application/json' \\
  -H ${header} \\
  --data-binary '${body.replaceAll("'", "'\\''")}'`
}
function operation(path, verb, entry) {
  const body = entry.requestBody?.content['application/json']
  const params = entry.parameters?.filter((p) => p.name !== 'X-Workspace') ?? []
  const sample = body?.example
  return `<details class="api-entry"><summary>${badge(verb.toUpperCase(), verb === 'get' ? 'mint' : 'blue')}<code>${e(path)}</code><span>${e(entry.summary)}</span>${i('down', 15)}</summary>
 <div><b>${e(entry.tags[0])}</b> · ${e(entry['x-role'])}<p>${e(entry.description)}</p>
 ${params.map((p) => `<p><code>${e(p.name)}</code>　${e(p.in)} · ${p.required ? '必填' : '可选'}　${e(p.description || p.schema?.enum?.join(' / ') || p.schema?.type)}</p>`).join('')}
 ${sample ? `<small>请求示例 · 请按实际业务替换编号和版本</small><pre>${e(JSON.stringify(sample, null, 2))}</pre>` : ''}
 </div></details>`
}
export function docsView(data) {
  const catalog = Object.entries(data.paths).flatMap(([path, actions]) =>
    Object.entries(actions).map(([verb, entry]) => operation(path, verb, entry)),
  )
  const initial = s.packInfo.inbox[0]?.text || '请帮我确认办理流程'
  return (
    title(
      'API 文档',
      '其他应用可以调用接力分流、查询进度和核对回执。',
      btn('go', '模型 API', 'spark', 'btn', 'api') +
        `<a class="btn soft" href="/openapi.json" download="relaydesk-openapi.json">${i('download', 16)}下载 OpenAPI</a>`,
    ) +
    `<div class="stack"><section class="panel plain api-panel"><div class="row"><div class="actions">${badge('POST', 'blue')}<code class="full-endpoint">${e(href())}</code></div>${btn('docs-copy', '复制地址', 'copy', 'link', 'url')}</div>
 <div class="connection-grid snippet-grid"><div class="api-preview">
 <label for="api-sample">试算一条请求</label>
 <textarea id="api-sample" rows="3" minlength="2" maxlength="1600">${e(initial)}</textarea>
 <p>按在用策略返回处理组与步骤，不创建工单，不使用个人云端 API Key。</p>
 ${btn('docs-run', '发送试算请求', 'play', 'btn primary', '', !can('reviewer', 'developer', 'operator'))}
 <div aria-live="polite" id="api-result"></div></div>
 <div class="api-client"><div class="row"><div class="api-lang" role="group" aria-label="示例代码语言"><button data-do="docs-lang" data-val="curl" aria-pressed="true">cURL</button><button data-do="docs-lang" data-val="python" aria-pressed="false">Python</button></div>
 ${btn('docs-copy', '复制代码', 'copy', 'link', 'code')}</div><pre data-lang="curl" id="api-code"></pre>
 <p>${s.info.auth ? '先在本机设置 RELAY_TOKEN，示例不会包含你的访问令牌。' : '单人模式使用 X-Workspace 选择空间。启用身份验证后改用个人 Bearer 令牌。'}</p></div></div></section>
 <section class="panel plain api-panel"><div class="row"><h2>接口目录 · ${catalog.length}</h2><input id="api-filter" type="search" placeholder="按名称、路径或方法查找" aria-label="筛选接口"></div>
 <p>点开查看参数与权限。{pack} 当前为 <code>${e(s.pack)}</code>，{job} 请用任务 ID。POST 仅接收 JSON，请求体上限为 1 MiB。</p>
 <div id="api-catalog">${catalog.join('')}</div><p id="api-no-results" hidden>没有匹配的接口。</p></section></div>`
  )
}
function update() {
  const block = $('api-code')
  if (block) block.textContent = codeFor(block.dataset.lang)
}
export function docsInput(t) {
  if (t.id === 'api-sample') {
    update()
    $('api-result').textContent = ''
  }
  if (t.id === 'api-filter') {
    const term = t.value.trim().toLowerCase()
    let n = 0
    for (const entry of document.querySelectorAll('.api-entry')) {
      entry.hidden = !entry.querySelector('summary').textContent.toLowerCase().includes(term)
      if (!entry.hidden) n++
    }
    $('api-no-results').hidden = !!n
  }
}
export async function docsAction(key, val) {
  if (key === 'docs-init') return update()
  if (key === 'docs-copy') {
    const source = val === 'url' ? href() : $('api-code').textContent
    try {
      await navigator.clipboard.writeText(source)
      toast('已复制')
    } catch {
      modal('手动复制', `<pre>${e(source)}</pre>`)
    }
  }
  if (key === 'docs-lang') {
    for (const b of document.querySelectorAll('.api-lang button'))
      b.setAttribute('aria-pressed', String(b.dataset.val === val))
    $('api-code').dataset.lang = val
    update()
  }
  if (key === 'docs-run') {
    const box = $('api-result')
    const text = $('api-sample').value.trim()
    if (text.length < 2) {
      box.textContent = '请填写完整的请求。'
      return
    }
    box.innerHTML = '<p>试算中…</p>'
    const start = performance.now()
    try {
      const r = await api(apiPath('preview'), { text })
      if (!box.isConnected || text !== $('api-sample').value.trim()) return
      box.innerHTML = `<div class="advice-result">${badge('200 · ' + Math.round(performance.now() - start) + ' ms', 'mint')}<h3>${e(r.procedure.label)} · ${e(r.procedure.doc)}</h3><details><summary>查看完整 JSON</summary><pre>${e(JSON.stringify(r, null, 2))}</pre></details></div>`
    } catch (err) {
      if (box.isConnected && text === $('api-sample').value.trim())
        box.innerHTML = `<p class="warning" role="alert">${e(err.message)}</p>`
    }
  }
}
