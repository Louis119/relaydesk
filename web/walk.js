/** The sample state, code lines, model comparisons and fault records are embedded at build time. */
;(() => {
  const d = relayLesson,
    ticket = d.transcript,
    example = d.strategy.lessons.service,
    challenge = d.strategy.extra.challenged
  const $ = (id) => document.getElementById(id)
  const esc = (input) =>
    String(input ?? '').replace(
      /[<>&"']/g,
      (c) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&#39;' })[c],
    )
  const icons = {
    arrow: 'M4 12h16m-6-6 6 6-6 6',
    back: 'M20 12H4m6-6-6 6 6 6',
    tick: 'm5 12 4 4L19 6',
    next: 'm10 6 6 6-6 6',
    close: 'm6 6 12 12M6 18 18 6',
    reset: 'M4 11a8 8 0 1 1 1 6M4 4v7h7',
    book: 'M12 6C9 4 6 4 3 5v14c3-1 6-1 9 1 3-2 6-2 9-1V5c-3-1-6-1-9 1v14',
    code: 'm7 7-5 5 5 5m10 0 5-5-5-5m-3-4-4 18',
    db: 'M4 6v12c0 4 16 4 16 0V6M4 6c0-4 16-4 16 0S4 10 4 6Zm0 6c0 4 16 4 16 0',
    inbox: 'M4 12 7 4h10l3 8v7H4zM4 12h5l1 3h4l1-3h5',
    branch: 'M6 4v14m0-7h6q6 0 6-5m-9 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0zm12-14a3 3 0 1 1-6 0 3 3 0 0 1 6 0z',
    pulse: 'M2 12h5l3-8 4 16 3-8h5',
    check: 'M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h8M9 11l3 3 9-9',
    receipt: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h5',
    send: 'm3 9 18-6-7 18-3-8-8-4zm8 4L21 3',
    panel: 'M4 4h16v16H4zM4 9h16M10 9v11',
    layers: 'm12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
    clock: 'M12 7v5l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z',
    info: 'M12 11v5M12 8v.1M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z',
    full: 'M9 4H4v5m11 11h5v-5M4 4l6 6m10 10-6-6',
    user: 'M5 21v-2c0-7 14-7 14 0v2M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
  }
  const glyph = (name, size = 18) =>
    `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" fill="none"><path d="${icons[name] || icons.arrow}"/></svg>`
  const button = (action, value, body, cl = '', disabled = false) =>
    `<button type="button" data-action="${action}" data-val="${esc(value)}" class="${cl}" ${disabled ? 'disabled' : ''}>${body}</button>`
  const mark = (text, kind = '') => `<span class="tag ${kind}">${esc(text)}</span>`
  const fmt = (s) => `<code>${esc(s)}</code>`
  const route = (k, pack = 'service') => d.strategy.lessons[pack].routes[k] || k
  const hint = (s, kind = '') =>
    `<div class="note ${kind}">${glyph(kind === 'good' ? 'tick' : 'info', 17)}<div>${s}</div></div>`
  const number = (n) => String(n).padStart(2, '0')
  const pair = (a, b) => `<div class="kv"><span>${esc(a)}</span><strong>${b}</strong></div>`
  const table = (...rows) => `<div class="pairs">${rows.map((x) => pair(...x)).join('')}</div>`
  const scoreboard = (a, b, c) =>
    `<div class="kpis">${[a, b, c].map(([k, v, t]) => `<div><small>${k}</small><b class="${t || ''}">${v}</b></div>`).join('')}</div>`

  let page = 'walk',
    step = 0,
    trial = 0,
    selected = '',
    flags = [],
    fault = 0,
    arch = 0,
    pack = 'service',
    mode = 'fallback_standard',
    plugin = 0,
    drill = 0,
    exampleIndex = 0,
    lineIndex = 0,
    quiz = 0,
    answer = -1,
    snippet = ''
  const sections = {
    walk: '走一张单',
    map: '看架构',
    fault: '故障恢复',
    models: '模型对照',
    python: '手写 Python',
    build: '动手改造',
  }
  const course = [
    ['接收', 'inbox', '一条提醒，该交给谁？', '提交请求', 'receive', 'schema'],
    ['排队', 'layers', '队列停了，请求会丢吗？', '让工作进程领取', 'stage', 'dispatch', 'claim'],
    ['分流', 'branch', '为什么分给了账务组？', '核对处理单', 'classify', 'sop'],
    ['审批', 'user', '改派后，流程也要跟着变', '批准并写入', 'approve', 'stamp'],
    ['交接', 'receipt', '怎么知道真的写进去了？', '用这次纠正做回放', 'commit', 'dedupe'],
    ['回放', 'pulse', '两个方案，哪个能发布？', '演练发布方案 B', 'compare', 'gate', 'propose'],
    ['复查', 'panel', '多了 24 条历史案例，结论变了吗？', '修复这三条误派', 'guard', 'narrow'],
    ['修正', 'code', '给规则加上例外，再测一次', '查看本轮结果', 'match', 'narrow'],
    ['复盘', 'check', '新策略生效，旧工单保持原样', '看看整个架构', 'publish', 'guard'],
  ]
  const captions = {
    practice_route: ['先查修正条件', '原策略按流程顺序返回第一个匹配的组。新条件命中时可以先返回技术组。'],
    practice_handover: [
      '一单一份',
      '同一编号重复写入时应复用已有记录。练习用字典表示，平台版用持久化的回执与唯一键。',
    ],
    practice_replay: ['逐行比较', '给每条题保留旧版和新版各自是否正确。同样的总分可能对应不同的错题。'],
    receive: [
      'FastAPI 把 JSON 交给 Python 函数',
      'pack 是业务包代号，cmd 是校验后的批次。Depends(who) 先确认操作者，再把身份作为参数传入。',
    ],
    schema: [
      '先规定每条请求的形状',
      'Request 是 Pydantic 定义的数据类型。编号需要符合正则表达式，正文长度限定在 2 到 1600 个字符。',
    ],
    intake: [
      '把输入变成统一格式',
      'decode 把表单、CSV 或其他来源转成同一种请求。preview 为真时，函数提前返回，数据不入库。',
    ],
    insert: [
      '一次数据库提交完成两件事',
      '新增任务后调用 stage 登记待投递记录。任何一步失败，这个事务整体回滚。',
    ],
    stage: [
      '把“还要发一条消息”记在数据库',
      'outbox 是待投递表。与工单用同一个 db 连接写入，任务入库时就知道还欠哪次投递。',
    ],
    dispatch: [
      '调度进程负责把编号送进队列',
      'pipe 批量执行 Redis 命令。xadd 写入的是 job 和 generation。未被领取的记录可由调度器重新投递。',
    ],
    claim: [
      '只有抢到执行权的进程才能处理',
      'UPDATE 同时验证任务编号、投递代次、状态与执行时间。另一进程拿到重复消息时，更新不到这一行。',
    ],
    read: [
      '多个进程共用一个消费组',
      'xreadgroup 每次读一条新消息。xautoclaim 接管已经读取、但超时未确认的消息。',
    ],
    classify: [
      '两层 for 循环，命中就返回',
      '先按流程顺序找组，再逐一检查它的关键词。账务组排在技术组前面，return 会结束整个函数。',
    ],
    route: [
      '新条件先于原来的关键词生效',
      'enumerate 同时给出序号和规则。命中后直接返回被指定的组，没命中才走原先的分类。',
    ],
    sop: [
      '按代号查预先登记的流程',
      '从 Pack 里找到对应的 Procedure。组名、处理步骤、文档版本由配置决定，紧急词只影响业务优先级。',
    ],
    approve: [
      '用复核人选定的组重新取流程',
      'target 来自人工改派或原建议。不能只改界面上的组名，写入数据也要改用技术组的步骤。',
    ],
    stamp: [
      '从准备建议切换到提交动作',
      'phase 改为 commit，generation 加 1。之前执行分类的旧消息已不能触发本轮写入。',
    ],
    commit: [
      '先查旧回执，再决定要不要写',
      'prior 已存在就跳过 put。写完再查一次，核对工具、回执编号和批准内容的摘要。',
    ],
    dedupe: [
      '并发写入也要有最后一层约束',
      '同一任务使用相同 token。数据库的唯一键让后到的写入跳过插入，随后读取已存在的回执。',
    ],
    compare: [
      '同一句话，分别交给两版策略',
      'left 是原处理组，right 是新处理组。逐条与人工给定的正确组对照，全程没有调用交接工具。',
    ],
    gate: [
      '守住已经做对的案例',
      '只要有一条旧案例由对变错，就记入 blocks。还要检查本次纠正是否生效、有没有改善以及模型是否异常。',
    ],
    guard: [
      '发布前，再检查一次底稿',
      '如果人工标注、导入集、业务包或当前版本发生改变，过去的成绩就不能授权这次发布。',
    ],
    publish: [
      '更新策略指针，同时增加轮次',
      '新请求取当前 active，旧请求保留原 policy。即使后来回滚到同一版本，epoch 依然会增加。',
    ],
    propose: [
      '只用开发集选初始条件',
      '先从人工纠正的文本与词表里找特征。比较已有冲突数量，保留集留到回放时检验。',
    ],
    narrow: [
      '从反例里找能排除的词',
      '在被误派的目标组中找线索，排除会影响已知正例的词。每次选能覆盖最多剩余误派的词，最多四个。保留集不参与提词。',
    ],
    match: [
      '全都满足，而且没有例外',
      'all 要求每个必选词都在原文里。只要有一个排除词出现，any 返回真，这条条件就会被跳过。',
    ],
    fence: [
      '租约失效的旧进程不能回填结果',
      '任务仍在执行、凭证仍属于自己、租期仍有效，三个条件要同时成立。检查失败就抛出 LostClaim。',
    ],
    reap: [
      '按数据库时钟回收过期任务',
      '调度器定期取回运行超时的任务。SKIP LOCKED 会跳过其他调度器已经锁定的行。',
    ],
    crash: [
      '在最容易重复写入的位置退出',
      '这是独立验收子进程的故障注入。交接单已提交，主任务还没来得及更新为 done，进程退出码为 87。',
    ],
    model: [
      '哪些请求值得调用模型？',
      'fallback 只在规则没有找到关键词时调用本机模型。model 会让模型优先选择处理组，显式修正规则仍然优先。',
    ],
    choose: [
      '只接受约定选项',
      '模型只能返回给定的一个字母。输出无法映射到已登记的组时，实时任务回退到规则，回放会阻止该方案发布。',
    ],
    mail: [
      '邮件导出只是另一种字典',
      '把 message_id 作为请求编号，标题和正文拼成一段话。不需要给系统邮箱密码。',
    ],
    issue: ['换成研发系统的导出格式', '从 key、title 和 steps 拼出同一个 Request。下游调度和审批完全复用。'],
    course: ['换成课程反馈', '课程和反馈组成正文，request_no 是唯一编号。把自家上游字段改到这里。'],
    teach: [
      '接入新的目标清单',
      '教务插件写入自己的表，用同一个 token 去重。lookup 按这个编号读取回执，供平台核验。',
    ],
  }

  function codeLines(k, full = false, focus = d.snips[k].focus) {
    const r = d.snips[k],
      total = r.lines.length,
      n = full ? total : Math.min(10, total)
    const offset = full ? 0 : Math.max(0, Math.min(r.focus - 4, total - n))
    const visible = r.lines.slice(offset, offset + n)
    const indent = full
      ? 0
      : Math.min(...visible.filter((x) => x.trim()).map((x) => x.match(/^\s*/)[0].length))
    return `<pre class="code-lines" aria-label="${esc(r.file)} 源码"><code>${visible
      .map((line, n) => {
        let cursor = indent,
          out = ''
        for (const [x, y, cls] of r.tokens[offset + n]) {
          if (y <= indent) continue
          out +=
            esc(line.slice(cursor, x)) + `<i class="${cls}">${esc(line.slice(Math.max(x, indent), y))}</i>`
          cursor = y
        }
        return `<span class="line ${n + offset === focus ? 'highlight' : ''}"><span class="no">${n + offset + r.start}</span><span>${out + esc(line.slice(cursor)) || ' '}</span></span>`
      })
      .join('')}</code></pre>`
  }
  function codePanel(keys) {
    if (!keys.includes(snippet)) snippet = keys[0]
    const r = d.snips[snippet],
      [head, desc] = captions[snippet]
    return `${button('return', '', glyph('back', 14) + ' 返回本步', 'plain mobile-only return-step')}<div class="code-full"><div class="box-cap"><b>${glyph('code', 17)} 对应源码</b>${button('show', snippet, glyph('full', 14) + ' 完整代码', 'plain')}</div>
 <div class="editor"><div class="editor-top"><span>${esc(r.file)} · L${r.start + r.focus}</span><span>PY</span></div>
 ${codeLines(snippet)}</div>
 <div class="explain"><h3>${esc(head)}</h3><p>${esc(desc)}</p></div>
 ${keys.length > 1 ? `<div class="tabs code-tabs">${keys.map((k) => button('snippet', k, esc(d.snips[k].name) + '<span>()</span>' + (k === 'stamp' ? ' · 入队' : k === 'approve' ? ' · 流程' : k === 'gate' ? ' · 检查' : k === 'compare' ? ' · 对照' : ''), k === snippet ? 'active' : '')).join('')}</div>` : ''}</div>`
  }
  function showCode(key) {
    const r = d.snips[key],
      sheet = $('sheet')
    sheet.innerHTML = `<div class="sheet-head"><div><small>${esc(r.file)}　L${r.start}–${r.start + r.lines.length - 1}</small><h2>${esc(r.name)}${key === 'schema' ? '' : '()'}</h2></div>${button('close', '', '关闭 ' + glyph('close'), 'secondary')}</div><div class="editor">${codeLines(key, true)}</div><p class="under">${esc(captions[key][1])}</p>`
    sheet.showModal()
    sheet.querySelector('.highlight')?.scrollIntoView({ block: 'center' })
  }
  function header(heading, sub, controls = '') {
    return `<section class="head"><div><h1>${heading}</h1><p>${sub}</p></div>${controls}</section>`
  }
  function steps(values, current, action) {
    return `<div class="steps" style="--n:${values.length}" aria-label="步骤">${values.map(([name, icon], i) => button(action, i, `<span class="bubble">${glyph(i < current ? 'tick' : icon, 17)}</span><span>${esc(name)}</span>`, i === current ? 'active' : i < current ? 'past' : '')).join('')}</div>`
  }
  function layout(left, keys, actions = '') {
    return `<div class="training-grid"><article class="card scenario">${button('jump', '', '查看本步源码 ' + glyph('code', 14), 'jump mobile-only')}${left}${actions ? `<div class="proceed">${actions}</div>` : ''}</article><aside id="codebox" class="card codebox" data-keys="${keys.join(',')}">${codePanel(keys)}</aside></div>`
  }
  function sourceLine(text, focus = []) {
    const terms = focus.filter((v) => text.includes(v)).sort((a, b) => b.length - a.length)
    let lines = ''
    for (let n = 0; n < text.length;) {
      const term = terms.find((word) => text.startsWith(word, n))
      if (term) {
        lines += '<' + 'mark>' + esc(term) + '</mark>'
        n += term.length
      } else {
        lines += esc(text[n])
        n++
      }
    }
    return lines
  }
  const message = (emphasis = []) =>
    `<section class="message"><div class="mail-id">${glyph('inbox', 16)} ${ticket.source.ref}<span>企业服务台</span></div><p>${sourceLine(ticket.source.text, emphasis)}</p></section>`
  const statePill = (idx) => {
    const item = ticket.states[idx]
    return `<div class="state-bits">${mark('阶段 ' + item.phase)}${mark('状态 ' + item.state, item.state === 'done' ? 'green' : 'blue')}${mark('清单 ' + item.receipts + ' 份')}</div>`
  }
  const changes = (r, filter = 'loss', p = 'service') => {
    const items = r.changes.filter((row) => row.change === filter)
    if (!items.length)
      return hint(
        filter === 'loss' ? '没有把原本正确的案例改错。' : '没有新增正确案例。',
        filter === 'loss' ? 'good' : '',
      )
    return `<div class="cases">${items.map((row) => `<div class="case"><div><small>${esc(row.id)}</small>${esc(row.text)}</div><span>${esc(route(row.before, p))} ${glyph('arrow', 13)} <b class="${filter === 'loss' ? 'red' : 'green'}">${esc(route(row.after, p))}</b></span></div>`).join('')}</div>`
  }
  function score(r) {
    return scoreboard(
      ['正确 / ' + r.after.total, r.before.correct + ' → ' + r.after.correct],
      ['改善', '+' + r.wins, 'green'],
      ['退化', r.losses, r.losses ? 'red' : 'green'],
    )
  }
  function walkthrough() {
    const [name, , headline, actionTitle, ...keys] = course[step]
    let next = actionTitle
    const t = ticket,
      group = example.routes
    const smaller = course.map((row) => row.slice(0, 2))
    const left = [
      `<div class="box-cap"><b>${glyph(course[step][1])} ${name}</b>${mark('第 ' + (step + 1) + ' / ' + course.length + ' 步', 'blue')}</div><h2>${headline}</h2>`,
    ]
    const explain = (s) => left.push(`<p class="lead">${s}</p>`)
    let how = 'forward',
      disabled = false
    switch (step) {
      case 0:
        left.push(message())
        explain(
          '同事在服务台提交了这句话。内容交给程序前，先检查请求编号和正文，隐藏邮箱、电话等常见敏感字段。',
        )
        left.push(
          table(
            ['入口', 'POST /api/packs/service/jobs'],
            ['传入参数', fmt('pack = "service"')],
            ['本次请求', fmt('1 条记录')],
          ),
        )
        left.push(hint('点击下方按钮，按当时的执行记录往下走。页面只读，可以放心试错。'))
        break
      case 1:
        explain('系统先把任务和待投递记录一起存进 PostgreSQL，再让独立的调度进程把任务编号发给 Redis。')
        left.push(
          `<div class="route-chain"><span>${glyph('db', 23)}<b>PostgreSQL</b><small>工单＋待发送</small></span>${glyph('arrow')}<span>${glyph('clock', 23)}<b>调度器</b><small>取到期任务</small></span>${glyph('arrow')}<span>${glyph('layers', 23)}<b>Redis</b><small>通知进程领取</small></span></div>`,
        )
        left.push(
          table(
            ['队列中的编号', fmt(t.packet.job)],
            ['投递代次', fmt('generation = ' + t.packet.generation)],
            ['队列中的正文', '不传入队列'],
          ),
        )
        left.push(hint('调度器会重新发送未被领取的任务。重复消息由数据库按状态和代次挡住。'))
        break
      case 2: {
        left.push(message(['重复', '推送']))
        explain('程序先匹配到「重复」，建议交给账务组。看原文，重复的究竟是什么？试着选择你认为该接单的组。')
        left.push(
          `<div class="targets">${Object.entries(group)
            .map(([k, v]) => button('select', k, v, k === selected ? 'active' : ''))
            .join('')}</div>`,
        )
        const right = selected === t.approved.target
        left.push(
          selected
            ? right
              ? hint('选对了。重复的是通知发送，应该走技术组的故障受理流程。', 'good')
              : hint(
                  `这里的诉求是排查推送异常，${esc(group[selected])}无法处理。再对照「重复」后面的动词试试。`,
                  'bad',
                )
            : hint(
                '原建议为 ' +
                  mark(t.plan.procedure.label, 'amber') +
                  '，依据是 ' +
                  fmt(t.plan.decision.evidence[0]) +
                  '。',
              ),
        )
        left.push(statePill(2))
        disabled = !right
        break
      }
      case 3:
        left.push(
          `<div class="pair-flow"><div><small>系统建议</small><h3>${esc(t.plan.procedure.label)}</h3><p>${esc(t.plan.procedure.doc)}</p></div>${glyph('arrow', 21)}<div><small>人工改派</small><h3>${esc(t.approved.label)}</h3><p>${esc(t.approved.doc)}</p></div></div>`,
        )
        left.push(`<ol class="checklist">${t.approved.steps.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>`)
        left.push(hint('<strong>收录为回放案例</strong><br>' + esc(t.approved.note)))
        explain('批准只登记审批内容与写入任务。实际写入由工作进程完成。')
        left.push(statePill(2))
        break
      case 4:
        left.push(
          `<div class="receipt"><span>${glyph('tick', 25)}</span><div><small>交接已核验 · ${esc(t.approved.label)}</small><b>${esc(t.receipt)}</b></div></div>`,
        )
        explain('同一个工单号先后参与两次排队。第一次生成建议，第二次带上批准内容执行交接。')
        left.push(
          `<div class="state-table"><div><span>观察位置</span><span>阶段</span><span>代次</span><span>交接单</span></div>${[2, 3, 4].map((n, i) => `<div><span>${['待复核', '刚批准', '已核验'][i]}</span><span>${t.states[n].phase}</span><span>${t.states[n].generation}</span><span>${t.states[n].receipts} 份</span></div>`).join('')}</div>`,
        )
        left.push(hint('交接只创建本机清单记录。是否实际修好了通知系统，需要技术组另行确认。'))
        break
      case 5: {
        const r = example.trials[trial]
        explain(
          '保留这次人工判断，加上 52 条旧题。先在相同输入上试两个方案。选择卡片，看哪些旧题受到了影响。',
        )
        left.push(
          `<div class="duo">${example.trials.map((item, i) => button('trial', i, `<small>方案 ${'AB'[i]} ${mark(item.passed ? '可发布' : '已拦截', item.passed ? 'green' : 'red')}</small><b>${esc(item.candidate.patches[0].terms.join(' ＋ '))}</b><span>改派给技术组</span>`, i === trial ? 'chosen' : '')).join('')}</div>`,
        )
        left.push(score(r), changes(r))
        if (!trial) {
          next = '查看方案 B'
          how = 'safer'
        } else left.push(hint('通过这 53 条案例的检查后，仍需要人明确批准策略发布。'))
        break
      }
      case 6:
        explain(
          '导入 24 条带正确组的合成案例，再用 77 条材料重跑发布前后的策略。两边总分相同，却有三条原本正确的请求被改错。',
        )
        left.push(score(challenge), changes(challenge))
        left.push(hint('共同点是“推送”指的是凭证的传递方式。用户真正要处理的是账务问题。', 'bad'))
        break
      case 7: {
        const edits = challenge.proposal.edits,
          result = d.choices[flags.join('')]
        explain('原规则是「重复＋推送」转技术组。试着点选下方排除词，让真正的收付核查仍然回到账务组。')
        left.push(
          `<div class="targets exceptions">${edits.map(({ term }, i) => button('flag', i, (flags.includes(i) ? glyph('tick', 15) : '+ ') + esc(term), flags.includes(i) ? 'active' : '')).join('')}</div>`,
        )
        left.push(
          scoreboard(
            ['正确 / 77', result.correct],
            ['修复', '+' + result.wins, 'green'],
            ['新退化', result.losses, 'green'],
          ),
        )
        left.push(
          `<div class="cases">${edits
            .map(({ term, cases }) => {
              const row = challenge.changes.find((x) => x.id === cases[0])
              const wrong = result.remaining_errors.includes(row.id)
              return `<div class="case"><div><small>${row.id}</small>${sourceLine(row.text, [term])}</div>${mark(wrong ? '仍误派' : '已修复', wrong ? 'amber' : 'green')}</div>`
            })
            .join('')}</div>`,
        )
        if (flags.length !== edits.length) {
          next = '试用全部建议'
          how = 'all'
        } else
          left.push(hint('3 条误派都修复了。这里的 8 种组合均由项目的 Python 决策函数提前计算。', 'good'))
        break
      }
      case 8:
        left.push(
          `<div class="receipt"><span>${glyph('check', 24)}</span><div><small>本轮演练已完成</small><b>当前策略 v${t.active} · 旧工单仍为 v${t.approved.policy}</b></div></div>`,
        )
        left.push(
          table(
            ['第一次评测', '53 条，纠正 1 条，退化 0 条'],
            ['补进反例', '77 条，改善 3 条，退化 3 条'],
            ['收窄条件', '77 条，修好 3 条，退化 0 条'],
            ['实际写入', '只交接了最初的 1 条请求'],
          ),
        )
        left.push(hint('新策略仍有 16 条错误。手工收集更多反例、回放、再审批，是下一轮工作的起点。'))
        left.push(
          `<div class="inline">${button('section', 'python', '自己写三个函数', 'plain')}${button('section', 'fault', '看看崩溃后会怎样', 'plain')}</div>`,
        )
        how = 'map'
    }
    const actions =
      button('back', '', glyph('back', 16) + ' 上一步', 'secondary', step === 0) +
      button(how, '', esc(next) + ' ' + glyph('arrow', 17), 'primary', disabled)
    return (
      header(
        '一张工单的代码之旅',
        '跟着 SD-4101 走一轮。每一步都能打开项目里的原函数。',
        button('reset', '', glyph('reset', 15) + ' 重来', 'plain'),
      ) +
      steps(smaller, step, 'step') +
      layout(left.join(''), keys, actions)
    )
  }

  const mapData = [
    [
      'inbox',
      'FastAPI',
      '接收请求',
      'HTTP 是入口。数据先经过身份和格式校验，再由接入适配器把请求转成编号和正文。',
      '为什么不把计算放在接口里？',
      '接单后可以立即返回编号，耗时推理与工具调用交给别的进程。',
      'receive',
      'intake',
      'schema',
    ],
    [
      'db',
      'PostgreSQL',
      '记住任务',
      '任务、审批、策略、历史反馈与待投递记录放在同一个数据库。它决定当前任务和版本的状态。',
      '两次提交会有两份工单吗？',
      '空间、业务包、任务类型和来源号构成唯一键。同内容重复提交会复用原任务，换内容复用编号会被拒绝。',
      'stage',
      'insert',
    ],
    [
      'clock',
      '调度器',
      '安排投递',
      '独立进程按到期时间、调度优先级和已等待时间发送工作。它也会处理已过期的执行租约。',
      '低优先级会一直排不到吗？',
      '每多等待 30 秒增加一档排序权重。这里是投递顺序，进入 Redis 后不保证严格的完成先后。',
      'dispatch',
      'reap',
    ],
    [
      'layers',
      'Redis',
      '传递编号',
      '业务请求和回放各有一条消息流，分别由业务进程和回放进程读取。消息只有 job 与 generation，不含请求正文。',
      '读到通知就能直接执行吗？',
      '还要去 PostgreSQL 更新任务状态，只有当前代次且仍然排队的记录可以被领取。',
      'read',
      'claim',
    ],
    [
      'code',
      'Worker',
      '制定方案',
      '工作进程按任务入队时绑定的策略做判断，读取相应的流程资料，生成待复核的处理单。',
      '多久处理完？',
      '一般任务用规则完成。启用模型后可能需要更长时间，独立心跳会尝试续租，失效的进程不能提交旧结果。',
      'route',
      'sop',
      'fence',
    ],
    [
      'user',
      '人工复核',
      '决定授权',
      '复核人核对证据，选择处理组，必要时改派或驳回。批准后签入要提交的具体内容。',
      '两个人同时点同意呢？',
      '程序锁定任务并校验 rev。第一次决定使版本号增加，第二次旧请求会收到 409。',
      'approve',
      'stamp',
    ],
    [
      'receipt',
      '交接工具',
      '写入与核验',
      '第二次领取工单时，先检查审批内容和已有回执，再执行幂等写入，最后核对回执内容。',
      '外部系统不支持按编号查询怎么办？',
      '若无法确定写入是否成功，不应盲目重试。先由人对账，或设计能按稳定编号去重与查询的下游接口。',
      'commit',
      'dedupe',
    ],
    [
      'pulse',
      '回放评测',
      '校验新规则',
      '复核人将样本收为反馈，维护者提交策略回放。独立的 evaluator 进程只做决策比较，两个业务进程可以继续接单。',
      '回放和真实业务共用什么？',
      '相同的业务包和 decide 函数。停掉回放进程时，业务仍能生成与交接工单。两边共用数据库、Redis 和可选的模型服务。',
      'compare',
      'gate',
      'guard',
    ],
  ]
  function architecture() {
    const item = mapData[arch]
    const renderNode = (idx) =>
      button(
        'arch',
        idx,
        `<span>${glyph(mapData[idx][0], 19)}</span><b>${mapData[idx][1]}</b><small>${mapData[idx][2]}</small>`,
        arch === idx ? 'chosen' : '',
      )
    const graph = `<div class="diagram"><div class="map-line">${[0, 1, 2, 3].map(renderNode).join('')}</div><div class="map-line second">${[4, 5, 6].map(renderNode).join('')}</div><div class="map-branch">${renderNode(7)}<div>${glyph('branch', 16)} 人工反馈进入评测<br>再次调用同一套决策函数</div></div></div>`
    const left = `<div class="box-cap"><b>${glyph('panel')} 点击模块看职责</b>${mark(number(arch + 1) + ' / 08')}</div>${graph}
 <h2 class="arch-name">${item[1]} · ${item[2]}</h2><p class="lead">${item[3]}</p>${hint('<b>' + item[4] + '</b><br>' + item[5])}`
    return (
      header(
        '哪些部分可以单独换？',
        '主流程从左上角开始。业务代码可以换，队列、审批、评测与版本控制继续复用。',
      ) +
      layout(
        left,
        item.slice(6),
        button('arch', (arch + 7) % 8, '上一个模块', 'secondary') +
          button('arch', (arch + 1) % 8, '下一个模块 ' + glyph('arrow'), 'primary'),
      )
    )
  }
  const phases = ['dispatch', 'claim', 'stamp', 'crash', 'reap', 'commit']
  const alt = ['stage', 'read', 'approve', 'dedupe', 'fence', 'dedupe']
  function failures() {
    const r = d.recovery,
      f = r.failure,
      x = f.trace[fault],
      o = d.outage
    const chain = f.trace.map((e, i) => [e.step, ['send', 'layers', 'check', 'pulse', 'clock', 'receipt'][i]])
    const left = `<div class="box-cap"><b>${glyph('pulse')} 故障演练</b>${mark('子进程实测', 'amber')}</div>
 <h2>${['重复发了两次消息', '数据库只准一次领取', '批准后才能开始写', '写入成功，进程却退出了', '原进程的执行权到期', '拿回原回执，完成交接'][fault]}</h2>
 <p class="lead">${esc(x.description)}</p>
 <div class="crash-line">${[
   ['任务阶段', x.phase],
   ['数据库状态', x.state],
   ['交接单', x.delivered + ' 份'],
 ]
   .map(([k, v]) => `<div><small>${k}</small><strong>${v}</strong></div>`)
   .join('')}</div>
 ${table(['当前代次', x.generation], ['本阶段尝试次数', x.attempts], ['故障进程', fault < 3 ? '还未启动' : '已经退出 · 退出码 ' + f.exit_code], ['旧进程回填', fault < 4 ? '尚未尝试' : '被拒绝'])}
 ${hint(['通知重复发生在网络与数据库之间。任务编号和代次没有变化。', '重复通知消费后还没有写入交接单。因为这次只准备了一份建议。', '此时的审批内容已冻结，即使下一秒更新策略，也会照原批准内容执行。', '现在交接清单已有 1 份，数据库却还显示 running。如果接手者直接再写，就可能多出一份。', '演练把租约设为 ' + f.lease_s + ' 秒。过期后先重试，再由下一个工作进程查回执。', '交接单总数保持 1。这个保证依赖下游的去重与查询能力，不能直接套到任意第三方接口。'][fault], fault === 3 ? 'bad' : fault === 5 ? 'good' : '')}
 `
    return (
      header('写完就崩溃，会多出一张单吗？', '这里重放保存的数据库状态。你现在操作的服务不会被停掉。') +
      steps(chain, fault, 'fault') +
      layout(
        left,
        [phases[fault], alt[fault]],
        button('fault', fault - 1, '上一步', 'secondary', !fault) +
          button(
            'fault',
            (fault + 1) % 6,
            (fault === 5 ? '从头再看' : '继续观察') + glyph('arrow'),
            'primary',
          ),
      ) +
      `<section class="more card"><h3>另外几项可复跑的实验</h3><div class="more-grid"><div><b>实际停掉 Redis</b><p>中断时提交 ${o.submitted} 条请求，再重复提交一遍。恢复后 ${o.reached_review} 条进入待审，丢失 ${o.lost} 条。仅批准 1 条，只有 1 份交接单。</p></div><div><b>两个独立工作进程</b><p>用合成数据提交 ${r.load.submitted} 条后重复整批提交，程序化审批后核验 ${r.load.distinct_receipts} 张不同的回执。两个进程各领取 ${r.load.claims_per_worker.join('、')} 次，含规划与写入两个阶段。</p></div></div>${o.isolation ? `<p><b>只停回放进程</b>　${o.isolation.stalled_replays} 个实验等待期间，业务进程仍将 ${o.isolation.reviewed_while_stopped} 条请求送达待复核，并核验了 ${o.isolation.verified_while_stopped} 份交接。回放进程重启后，${o.isolation.resumed} 个实验全部完成，没有新增交接。</p>` : ''}<small>在源码目录运行 python3 manage.py verify 即可重测。一次功能实验无法给出生产吞吐上限。</small></section>`
    )
  }
  const experiments = {
    fallback_standard: '规则未命中 · 关键词提示',
    fallback_context: '规则未命中 · 流程职责提示',
    model_context: '模型优先 · 流程职责提示',
    with_boundary: '再加入 24 条边界案例',
  }
  function models() {
    const data = d.model.experiments[pack]
    const r = data[mode]
    const left = `<div class="box-cap"><b>${glyph('branch')} 模型实测</b>${mark(d.model.model, 'blue')}</div>
 <div class="tabs segment">${Object.keys(d.model.experiments)
   .map((p) => button('pack', p, d.strategy.lessons[p].title, pack === p ? 'active' : ''))
   .join('')}</div>
 <div class="modes">${Object.entries(data)
   .map(([k, x], idx) =>
     button(
       'mode',
       k,
       `<span>${esc(experiments[k])}</span><small>${x.after.correct}/${x.after.total}</small>${mark(x.passed ? '可发布' : '已拦截', x.passed ? 'green' : 'red')}`,
       mode === k ? 'chosen' : '',
     ),
   )
   .join('')}</div>
 ${score(r)}${hint('实际调用 ' + r.calls + ' 次。' + (r.passed ? '旧案例没有退化，可以交给维护者决定是否发布。' : esc(r.blocks.join(' '))), r.passed ? 'good' : 'bad')}
 <div class="result"><h3>${r.losses ? '这些旧题被改错了' : '这些请求改善了'}</h3>${changes(r, r.losses ? 'loss' : 'win', pack)}</div>`
    return (
      header(
        '同一个本机模型，换个业务再测',
        '每一行都和规则基线逐条比较。切换业务或提示会显示当时的结果，不会发起新的模型请求。',
      ) +
      layout(left, ['model', 'choose', 'gate']) +
      `<div class="card more"><h3>怎样读这张成绩单？</h3><p>模型只能从允许的处理组中选一个。服务台初始集 52 条，不含本次人工反馈。加上 24 条边界案例后是 76 条。前面工单实验的 77 条还包含一条人工反馈。</p><p>这些都是写给功能验收的合成请求。保留集没有参与提取条件，但已在多次实验中查看，不能把这里的成绩直接当作新公司的效果。</p></div>`
    )
  }
  const drills = [
    [
      'practice_route',
      '请求分流',
      'branch',
      ['原策略', '重复 + 推送', '排除发票'],
      [
        '按已有流程表，先找到哪个关键词就返回哪个组。',
        '当两个词都出现时，先返回技术组。',
        '“发票”是例外词，还得继续查原有流程表。',
      ],
    ],
    [
      'practice_handover',
      '审批写入',
      'receipt',
      ['未批准', '首次写入', '同单重试'],
      [
        '未取得批准，book 应该空着。',
        '批准后查技术组的流程，观察 book 第一次变化。',
        '本次从已有的 book 开始，有相同内容就返回原单。',
      ],
    ],
    [
      'practice_replay',
      '回放改动',
      'pulse',
      ['原策略 → A', '原策略 → B'],
      [
        '两道题。a 是重复推送，b 是重复扣款。A 把含“重复”的都派给技术组。',
        '还是那两道题。B 要求“重复”和“推送”同时出现，注意比较 losses。',
      ],
    ],
  ]
  const symbol = {
    text: '工单正文',
    required: '同时命中',
    excluded: '任意排除',
    word: '当前词',
    team: '当前组',
    approved: '批准的组',
    number: '编号',
    record: '拟写入',
    book: '交接字典',
    target: '正确答案',
    was: '旧版正确',
    correct: '新版正确',
    before: '旧版得分',
    after: '新版得分',
    wins: '改对编号',
    losses: '改错编号',
    return: '返回值',
  }
  function describeLine(line, f) {
    if (Object.hasOwn(f.values, 'return')) return '已返回，调用方现在可以拿到下方的返回值。'
    const hints = [
      ['required, excluded', '把 policy 拆成两份列表。一份是必选词，另一份是例外词。'],
      ['if required', '空列表表示没加新条件。all 要求每个词都能在原文中找到。'],
      ['if not any', '只要找到一个例外词，就跳过下面的 return。'],
      ['for team', '按顺序取下一个组。以 _ 开头的变量在本练习里不需要用到。'],
      ['for word', '从这个组的关键词列表取下一个词。'],
      ['if word', '检查 word 是否在原文中。命中后，return 会退出整个函数。'],
      ['if not approved', '还没批准时，approved 是 None，条件成立。'],
      ['if team', '找到批准的组才能使用它的流程文档。'],
      ['record =', '组名和流程文档组成一个待写入的字典。'],
      ['if number in', '已经有同编号的记录时，再核对内容是否不同。'],
      ['if number not', '同一编号只写一次。已有记录就直接向后走。'],
      ['book[number] =', '用工单号作字典的键。点下一行，观察 book 的变化。'],
      ['for number', '从题库取下一条，拆成编号、文本和正确组。没有下一条就结束循环。'],
      ['was =', '调用旧版分流函数，把预测和正确答案比一次，得到 True 或 False。'],
      ['correct =', '用相同文本运行新版。两次比较用的是同一个正确答案。'],
      ['if not was', '原本做错、现在做对，才算修正。'],
      ['if was and', '原本做对、现在做错，才算退化。'],
      ['if was', '看旧版是否得分。'],
      ['if correct', '看新版是否得分。'],
      ['wins.append', '把这次改对的题号放进列表。'],
      ['losses.append', '把这次改错的题号留下，以后能回头看。'],
      ['return', '这一行将结束函数。下一步就能看到返回的值。'],
    ]
    return (
      hints.find(([prefix]) => line.trimStart().startsWith(prefix))?.[1] ||
      (line.includes('+=') ? '给当前版本加一分。' : '准备分数和列表，供后面的循环逐条更新。')
    )
  }
  function pythonLesson() {
    const [key, heading, , scenarios, blurbs] = drills[drill]
    const trace = d.frames[drill][exampleIndex],
      end = trace.length - 1
    const frame = trace[lineIndex],
      prev = trace[lineIndex - 1]?.values || {},
      vars = frame.values,
      last = lineIndex === end
    const unit = d.snips[key],
      line = unit.start + frame.focus
    function variable([k, v]) {
      const fresh = JSON.stringify(prev[k]) !== JSON.stringify(v)
      const text =
        v === null
          ? 'None'
          : v === true
            ? 'True'
            : v === false
              ? 'False'
              : k === 'return' && drill === 2
                ? '(' + v.map((x) => JSON.stringify(x)).join(', ') + ')'
                : JSON.stringify(v)
      return `<div class="vline ${fresh ? 'fresh' : ''}"><div><b>${k}</b><small>${symbol[k]}</small></div><code>${esc(text)}</code></div>`
    }
    const sample = `<div class="tabs segment">${scenarios.map((v, i) => button('samplePy', i, v, i === exampleIndex ? 'active' : '')).join('')}</div>`
    const controls =
      button('tracePy', lineIndex - 1, glyph('back', 16) + ' 上一行', 'secondary', !lineIndex) +
      button('tracePy', last ? 0 : end, last ? '回到开头' : '看返回值', 'plain') +
      button(
        'tracePy',
        last ? 0 : lineIndex + 1,
        last ? glyph('reset', 15) + ' 再走一遍' : '下一行 ' + glyph('arrow', 16),
        'primary',
      )
    const stage = `<article class="card line-panel"><div class="box-cap"><b>${glyph('code')} ${unit.name}()</b>${button('show', key, '展开函数', 'plain')}</div>
    <div class="editor"><div class="editor-top"><span>one_ticket.py　L${line} · ${last ? '返回后' : '执行前'}</span><span>${lineIndex + 1} / ${trace.length}</span></div>
     ${codeLines(key, true, frame.focus)}</div>
    <div class="inline line-actions">${controls}</div>
    <input id="trace-position" type="range" min="0" max="${end}" value="${lineIndex}" aria-label="跳到执行步骤">
    <div aria-live="polite">${hint(describeLine(unit.lines[frame.focus], frame), last ? 'good' : '')}</div>
   </article>
   <aside class="card locals"><div class="box-cap"><b>${glyph('layers')} ${heading} · 变量</b>${mark('高亮为刚变化的值', 'green')}</div>
   ${sample}<p>${blurbs[exampleIndex]}</p>
   <div class="varlist">${Object.entries(vars)
     .reverse()
     .sort(([a], [b]) => Number(b === 'return') - Number(a === 'return'))
     .map(variable)
     .join('')}</div>
   </aside>`
    return (
      header('用三个函数写一遍', '这是 Python 实际运行时记录的步骤。高亮行还没执行，点下一行观察变量变化。') +
      steps(
        drills.map((v) => [v[1], v[2]]),
        drill,
        'py',
      ) +
      `<div class="training-grid py-grid">${stage}</div>
    <section class="card more"><h3>轮到你来写</h3><p>下载练习，补齐 ${fmt('route')}、${fmt('handover')} 和 ${fmt('replay')}。在下载目录运行 ${fmt('python3 my_agent.py')}，每写完一个函数都能看到检查结果。两份文件都带 77 条合成工单，只用 Python 3，无需安装库或启动数据库。</p>
    <div class="inline lesson-get">${button('savePy', 'starter', '下载填空练习', 'primary')}${button('savePy', 'solution', '下载可运行参考版', 'secondary')}${button('section', 'build', '试试替换插件 ' + glyph('arrow', 15), 'plain')}</div></section>`
    )
  }
  function savePython(name) {
    const a = document.createElement('a')
    const url = URL.createObjectURL(new Blob([d.practice[name]], { type: 'text/plain;charset=utf-8' }))
    a.href = url
    a.download = name === 'solution' ? 'one_ticket.py' : 'my_agent.py'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 2000)
  }

  const chapters = [
    [
      '输入适配器',
      '把上游字段转成 Request',
      ['mail', 'issue', 'course'],
      '接入一个新来源时，系统至少需要哪两个字段？',
      ['编号和正文', '模型参数和提示词', '队列端口和密码'],
      0,
      '业务编号用于去重，正文用于路由。学校、邮箱和研发系统可以使用不同的原始字段名。',
    ],
    [
      '流程表',
      '配置目标组和处理步骤',
      ['sop', 'classify', 'route'],
      '人工把请求从账务组改派给技术组，哪些内容应该一起更新？',
      ['只改页面标题', '改组别并重新读取处理流程', '改掉所有以前交接的单'],
      1,
      '审批要冻结改派后的文档与步骤，历史工单不应被改写。',
    ],
    [
      '写入工具',
      '让重复提交能查回同一张单',
      ['teach', 'commit', 'dedupe'],
      '第三方写入超时了，重试前首先做什么？',
      ['换一个任务编号', '再写一条', '按原来的幂等键查询回执'],
      2,
      '超时不能证明没有写入。先按相同 token 核验，有了回执就复用。',
    ],
    [
      '验收案例',
      '把改动对旧业务的影响量出来',
      ['compare', 'guard', 'narrow'],
      '候选多做对 6 条，但错了 2 条以前做对的请求，能否直接发布？',
      ['不能，需要先检查两条退化', '可以，总分变高了', '重新训练模型后自动发布'],
      0,
      '一旦有旧案例从正确变错误，就要检查原因。发布是另一个有权限限制的命令。',
    ],
  ]
  function build() {
    const lesson = chapters[quiz],
      truth = lesson[5],
      done = answer === truth
    const left = `<div class="box-cap"><b>${glyph('code')} 二次开发</b>${mark('练习 ' + (quiz + 1) + ' / 4', 'blue')}</div>
 <h2>${lesson[1]}</h2>
 ${
   quiz === 0
     ? `<div class="tabs segment">${['服务台', '研发', '教务'].map((v, k) => button('plugin', k, v, k === plugin ? 'active' : '')).join('')}</div>
 <div class="adapter"><small>${['邮件导出', '缺陷单', '课程反馈'][plugin]}</small><p>${fmt(['message_id · subject · body', 'key · title · steps', 'request_no · course · feedback'][plugin])}</p>${glyph('arrow', 16)} ${fmt('Request(ref, text)')}</div>`
     : `<p class="lead">${['', '新建一个 Pack，为每组填写 Procedure，包含触发词、适用范围与文档编号，再把默认处理组配好。', '教务插件写入它自己的表。把发送到第三方的逻辑放进 put，把按编号查回执的逻辑放进 lookup。', '给每个请求准备正确组，划分开发样例和保留样例。上线前对照每一条变化。'][quiz]}</p>`
 }
 <h3>${lesson[3]}</h3><div class="quiz">${lesson[4].map((v, n) => button('answer', n, `<b>${'ABC'[n]}</b>${v}`, answer === n ? (n === truth ? 'correct' : 'wrong') : '')).join('')}</div>
 ${answer === -1 ? '' : hint((done ? '答对了。' : '再想一下。') + lesson[6], done ? 'good' : 'bad')}`
    return (
      header(
        '把服务台换成自己的业务',
        '四个小练习梳理扩展点。源码包里有一个完整的教务插件，可以在它的基础上开发。',
      ) +
      steps(
        chapters.map((r, n) => [r[0], ['inbox', 'layers', 'receipt', 'pulse'][n]]),
        quiz,
        'quiz',
      ) +
      layout(
        left,
        lesson[2],
        button('quiz', quiz - 1, '上一步', 'secondary', quiz === 0) +
          (quiz === 3
            ? button('reset', '', '回到工单 ' + glyph('arrow'), 'primary')
            : button('quiz', quiz + 1, '下一题 ' + glyph('arrow'), 'primary', !done)),
      ) +
      `<section class="card more"><h3>准备好后，亲手加一个插件</h3><p>在源码根目录运行 ${fmt('python3 manage.py scaffold --plugin partner')}。打开生成的 ${fmt('extensions/partner.py')}，先换一个词、加一条旧案例。首次启用前把 ${fmt('RELAY_BUNDLE=partner')} 写入项目的 .env，再执行 ${fmt('python3 manage.py rebuild')}。</p><p>随包的二次开发文档还说明了怎样核对插件自己的回执，以及如何在隔离环境中运行回放。</p></section>`
    )
  }

  function readUrl() {
    const [tab, key] = location.hash.slice(1).split('/')
    page = Object.hasOwn(sections, tab) ? tab : 'walk'
    const n = Number(key) - 1
    if (Number.isInteger(n) && n >= 0) {
      if (page === 'walk' && n < course.length) step = n
      if (page === 'map' && n < mapData.length) arch = n
      if (page === 'fault' && n < phases.length) fault = n
      if (page === 'python' && n < drills.length) {
        drill = n
        exampleIndex = 0
        lineIndex = 0
      }
      if (page === 'build' && n < chapters.length) {
        quiz = n
        answer = -1
      }
    }
  }
  function paint(top = true, anchor = '') {
    const screen = {
      walk: walkthrough,
      map: architecture,
      fault: failures,
      models,
      python: pythonLesson,
      build,
    }
    $('nav').innerHTML = Object.entries(sections)
      .map(([k, v]) => `<a href="#${k}" ${page === k ? 'aria-current="page"' : ''}>${v}</a>`)
      .join('')
    $('top-actions').innerHTML = document.body.dataset.standalone
      ? mark('免安装演练', 'green')
      : '<a class="back-app" href="/">返回工作台 ' + glyph('arrow', 15) + '</a>'
    $('stage').innerHTML = screen[page]()
    document.title = sections[page] + ' · 接力代码演练'
    $('proof').textContent =
      'RelayDesk　/　PostgreSQL ' +
      d.recovery.postgres.split(' ')[0] +
      '　/　Redis ' +
      d.recovery.redis +
      '　/　' +
      d.tests.passed +
      ' 项测试通过'
    const position = { walk: step, map: arch, fault, python: drill, build: quiz }[page]
    const url = '#' + page + (Number.isInteger(position) ? '/' + (position + 1) : '')
    if (location.hash !== url) {
      try {
        history.replaceState(null, '', url)
      } catch {}
    }
    if (top) window.scrollTo(0, 0)
    if (page === 'python') {
      const area = document.querySelector('.line-panel pre'),
        active = area.querySelector('.highlight')
      area.scrollTop =
        active.getBoundingClientRect().top -
        area.getBoundingClientRect().top +
        area.scrollTop -
        area.clientHeight * 0.45
    }
    const active = document.querySelector('.steps .active')
    if (active) {
      const bar = active.parentElement
      bar.scrollLeft = active.offsetLeft - bar.offsetLeft - (bar.clientWidth - active.offsetWidth) / 2
    }
    const activeNav = document.querySelector('[aria-current="page"]')
    $('nav').scrollLeft = activeNav.offsetLeft - $('nav').offsetLeft - 22
    if (anchor) {
      const current = Array.from(document.querySelectorAll('button[data-action]')).find(
        (b) => b.dataset.action + '|' + b.dataset.val === anchor,
      )
      if (current) current.focus({ preventScroll: true })
    }
  }
  document.addEventListener('click', (event) => {
    const btn = event.target.closest('button[data-action]')
    if (!btn || btn.disabled) return
    const { action, val } = btn.dataset,
      n = Number(val)
    let toTop = true
    switch (action) {
      case 'jump':
        $('codebox').scrollIntoView({ block: 'start' })
        return
      case 'return':
        document.querySelector('.scenario')?.scrollIntoView({ block: 'start' })
        return
      case 'py':
        drill = n
        exampleIndex = 0
        lineIndex = 0
        break
      case 'samplePy':
        exampleIndex = n
        lineIndex = 0
        toTop = false
        break
      case 'savePy':
        return savePython(val)
      case 'tracePy':
        lineIndex = Math.max(0, Math.min(n, d.frames[drill][exampleIndex].length - 1))
        toTop = false
        break
      case 'show':
        return showCode(val)
      case 'close':
        return $('sheet').close()
      case 'snippet': {
        snippet = val
        const box = $('codebox')
        box.innerHTML = codePanel(box.dataset.keys.split(','))
        box.querySelector('.active')?.focus({ preventScroll: true })
        return
      }
      case 'reset':
        step = 0
        trial = 0
        flags = []
        selected = ''
        page = 'walk'
        break
      case 'step':
        step = n
        break
      case 'back':
        step = Math.max(0, step - 1)
        break
      case 'forward':
        step = Math.min(course.length - 1, step + 1)
        break
      case 'safer':
        trial = 1
        toTop = false
        break
      case 'trial':
        trial = n
        toTop = false
        break
      case 'select':
        selected = val
        toTop = false
        break
      case 'flag':
        flags = flags.includes(n) ? flags.filter((x) => x !== n) : [...flags, n].sort()
        toTop = false
        break
      case 'all':
        flags = challenge.proposal.edits.map((_, i) => i)
        toTop = false
        break
      case 'map':
        page = 'map'
        arch = 0
        break
      case 'section':
        page = val
        break
      case 'arch':
        arch = n
        break
      case 'fault':
        fault = n
        break
      case 'pack':
        pack = val
        mode = 'fallback_standard'
        toTop = false
        break
      case 'mode':
        mode = val
        toTop = false
        break
      case 'plugin':
        plugin = n
        snippet = chapters[0][2][n]
        toTop = false
        break
      case 'quiz':
        quiz = n
        answer = -1
        plugin = 0
        break
      case 'answer':
        answer = n
        toTop = false
        break
      default:
        return
    }
    if (action !== 'plugin' && toTop) snippet = ''
    paint(toTop, toTop ? '' : action + '|' + val)
  })
  document.addEventListener('change', (event) => {
    if (event.target.id === 'trace-position') {
      lineIndex = Number(event.target.value)
      paint(false)
      $('trace-position').focus({ preventScroll: true })
    }
  })
  window.addEventListener('hashchange', () => {
    readUrl()
    snippet = ''
    paint()
  })
  readUrl()
  paint()
})()
