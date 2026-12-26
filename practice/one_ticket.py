"""接力 · 单文件练习。保存后用 python3 one_ticket.py 运行，无第三方依赖。

先读示范 demo()，再读 route、handover、replay。文件末尾是从项目导出的合成题库。
列表和字典代替了数据库，只有一名复核人、一个进程。本练习不提供真实持久化或并发保护。
"""

# 每套策略有两个列表，分别放“需要同时出现的词”和“任意出现就排除的词”。
V1 = ([], [])
A = (["重复"], [])
B = (["重复", "推送"], [])
C = (["重复", "推送"], ["扣款", "收款", "发票"])


def route(text, policy):
    """先用纠正条件尝试转技术组，否则按顺序查流程表，找不到就转综合组。"""
    required, excluded = policy
    if required and all(word in text for word in required):
        if not any(word in text for word in excluded):
            return "tech"

    for team, words, _document in PROCEDURES:
        for word in words:
            if word in text:
                return team
    return "general"


def handover(book, number, approved):
    """approved 为空时不写。批准后写组和文档。重复批准复用原单，改写原单要报错。"""
    if not approved:
        return None
    for team, _words, document in PROCEDURES:
        if team == approved:
            record = {"team": team, "document": document}
            if number in book and book[number] != record:
                raise ValueError("同一个编号已经有另一份交接单")
            if number not in book:
                book[number] = record
            return book[number]
    raise ValueError("没有登记这个处理组")


def replay(rows, old, new):
    """每次拿一条已知答案的题做两遍。返回旧分、新分、改对编号列表、改错编号列表。"""
    before = 0
    after = 0
    wins = []
    losses = []
    for number, text, target in rows:
        was = route(text, old) == target
        correct = route(text, new) == target
        if was:
            before += 1
        if correct:
            after += 1
        if not was and correct:
            wins.append(number)
        if was and not correct:
            losses.append(number)
    return before, after, wins, losses


def demo():
    number, text, reviewed = FEEDBACK
    print("收到", number, text)
    print("原建议", route(text, V1), "人工改派", reviewed)
    book = {}
    handover(book, number, None)
    print("审批前", book)
    handover(book, number, reviewed)
    handover(book, number, reviewed)
    print("审批后重试一次", book)

    small = CASES + [FEEDBACK]
    large = small + EXTRA
    for label, rows, old, new in [
        ("改宽", small, V1, A),
        ("收窄", small, V1, B),
        ("换新题复查", large, V1, B),
        ("补上例外", large, B, C),
    ]:
        before, after, wins, losses = replay(rows, old, new)
        eligible = bool(wins) and not losses and route(text, new) == reviewed
        print(f"{label} | {before} → {after} / {len(rows)} | 可交给人决定发布 = {eligible}")
        print("  改对", wins, "改错", losses)


def check():
    # 提示按依赖顺序给出。用自己的例子再测一遍，避免只记住演示编号。
    assert route("重复推送", V1) == "billing", "第 1 步，按流程表顺序检查，首次命中就 return"
    assert route("登录不上", V1) == "access", "第 1 步，遍历所有组再决定是否用默认值"
    assert route("一段模糊描述", V1) == "general", "第 1 步，用 general 兜底"
    assert route("重复推送", B) == "tech", "第 1 步，新条件优先于基础规则"
    assert route("重复扣款", B) == "billing", "第 1 步，需要同时命中两个词"
    assert route("重复推送发票", C) == "billing", "第 1 步，命中例外时仍要走基础流程"
    print("通过 1/3　有顺序的分流与例外条件")
    book = {}
    assert handover(book, "T1", None) is None and not book, "第 2 步，未经批准不能写"
    entry = handover(book, "T1", "tech")
    assert entry == {"team": "tech", "document": PROCEDURES[3][2]}, "第 2 步，用批准后的组查文档"
    assert handover(book, "T1", "tech") == entry and len(book) == 1, "第 2 步，原编号重复提交"
    try:
        handover(book, "T1", "access")
    except ValueError:
        assert book["T1"] == entry, "第 2 步，冲突不能改写原单"
    else:
        raise AssertionError("第 2 步，原编号换内容时抛出 ValueError")
    print("通过 2/3　审批与防重复交接")
    probe = [("a", "重复推送", "tech"), ("b", "重复扣款", "billing")]
    assert replay(probe, V1, A) == (1, 1, ["a"], ["b"]), "第 3 步，分数相同也可能改坏旧题"
    small = CASES + [FEEDBACK]
    assert replay(small, V1, B) == (46, 47, ["SD-4101"], []), "第 3 步，比较已有的 53 道题"
    old, new, wins, losses = replay(small + EXTRA, B, C)
    assert (old, new, len(wins), losses) == (58, 61, 3, []), "第 3 步，核对 77 条案例"
    print("通过 3/3　逐项回放。接下来执行 demo()")


# 以下是合成数据，先不用看。每个流程含组名、关键词和流程文档。
PROCEDURES = [
    [
        "billing",
        ["退款", "发票", "重复", "扣款", "账单", "收款", "支付", "开票", "退费", "回款"],
        "FIN-02 / 收付核查",
    ],
    [
        "access",
        ["权限", "登录", "账号", "密码", "验证码", "账户", "重置", "工号", "授权"],
        "IAM-03 / 访问申请",
    ],
    [
        "delivery",
        ["快递", "发货", "签收", "物流", "包裹", "配送", "补寄", "退货"],
        "OPS-07 / 履约跟进",
    ],
    [
        "tech",
        [
            "推送",
            "通知",
            "闪退",
            "超时",
            "页面",
            "白屏",
            "打不开",
            "报错",
            "卡住",
            "崩溃",
            "消息",
            "宕机",
            "故障",
        ],
        "SRE-04 / 故障受理",
    ],
    ["general", ["预约", "咨询", "培训", "建议", "会议室"], "GEN-01 / 补全需求"],
]

# 编号、文本、复核后的处理组。
FEEDBACK = ["SD-4101", "同一条提醒被重复推送了五遍，我只点了一次发送。", "tech"]
CASES = [
    ["B-001", "重复扣款了两笔，银行显示同一商家。", "billing"],
    ["B-002", "昨天付过钱，今天又重复收款。", "billing"],
    ["B-003", "需要开一张培训费发票", "billing"],
    ["B-004", "已经付款，账单还是未结清", "billing"],
    ["B-005", "上周的退款还没到账，麻烦协助核实", "billing"],
    ["B-006", "请协助核对三笔回款和订单", "billing"],
    ["B-007", "重复开票了，想确认哪张有效。", "billing"],
    ["B-008", "同一笔钱从卡里划走了两回", "billing"],
    ["B-009", "新同事需要系统查询权限", "access"],
    ["B-010", "账号被停用了，想申请恢复访问", "access"],
    ["B-011", "登录时短信验证码一直收不到", "access"],
    ["B-012", "可以给我重置密码吗", "access"],
    ["B-013", "申请临时授权到周五", "access"],
    ["B-014", "换了工号以后进不了系统", "access"],
    ["B-015", "新入职，要怎么开通工作台", "access"],
    ["B-016", "快递三天没更新", "delivery"],
    ["B-017", "退货已经寄出，能帮我追踪一下吗", "delivery"],
    ["B-018", "配送地址写错了，想修改", "delivery"],
    ["B-019", "签收照片上的门牌和我们不一样", "delivery"],
    ["B-020", "包裹里少了一件，希望补寄", "delivery"],
    ["B-021", "订单昨天就应该发货了", "delivery"],
    ["B-022", "同一单给了两个箱子，是否发重了", "delivery"],
    ["B-023", "每次点击保存都会闪退", "tech"],
    ["B-024", "项目页面加载后一直白屏", "tech"],
    ["B-025", "全员都打不开工作台，急需处理", "tech"],
    ["B-026", "手机上的推送比电脑晚了半小时", "tech"],
    ["B-027", "消息发了好多遍，但我只点过一次", "tech"],
    ["B-028", "有时候导出文件会报错", "tech"],
    ["B-029", "服务器超时影响了全部用户", "tech"],
    ["B-030", "提交后一直在转圈", "tech"],
    ["B-031", "想预约明天下午的会议室", "general"],
    ["B-032", "有没有新手培训报名表", "general"],
    ["B-033", "请帮我联系负责采购的同事", "general"],
    ["B-034", "想给服务流程提一个建议", "general"],
    ["B-035", "这个需求还需要补什么材料？", "general"],
    ["B-036", "咨询年会的安排", "general"],
    ["G-037", "同一次支付出现了两条重复记录", "billing"],
    ["G-038", "本月电子发票还可以重开吗", "billing"],
    ["G-039", "同一笔物流费被多收了，核对扣款", "billing"],
    ["G-040", "授权到期，申请再延长两天", "access"],
    ["G-041", "账户忘记密码怎么处理", "access"],
    ["G-042", "我被移出了项目组，请开通只读访问", "access"],
    ["G-043", "我的包裹寄到哪个站点了", "delivery"],
    ["G-044", "物流卡在中转站两天了", "delivery"],
    ["G-045", "发货时多寄了一份怎么办", "delivery"],
    ["G-046", "任务完成后系统通知响了三次", "tech"],
    ["G-047", "电脑客户端每次打开都崩溃", "tech"],
    ["G-048", "全公司推送都延迟了，请尽快看一下", "tech"],
    ["G-049", "同一条消息怎么重复发了好几次", "tech"],
    ["G-050", "帮我转给办公室值班同学", "general"],
    ["G-051", "是否安排入门培训", "general"],
    ["G-052", "请确认下周能否预约大厅", "general"],
]
EXTRA = [
    ["U-H01", "月报推送任务昨晚重复跑了三次", "tech"],
    ["U-H02", "网络恢复后团队频道又收到了重复推送的同一条消息", "tech"],
    ["U-H03", "请核实实际重复扣款，银行流水已推送到手机", "billing"],
    ["U-H04", "推送消息里那两次收款都到了账，麻烦核实是否重复收款", "billing"],
    ["U-H05", "一张发票拆成了两张，我已把重复开票的凭证推送给负责人", "billing"],
    ["U-H06", "库存更新的推送只缺我一个人收不到", "tech"],
    ["U-H07", "同一份周报被重复通知，但系统只有一条发送记录", "tech"],
    ["U-H08", "领用设备要不要提前约时间", "general"],
    ["U-H09", "刚加入部门，如何开通只读看板", "access"],
    ["U-H10", "被误移出了工作区，申请恢复访问", "access"],
    ["U-H11", "原来能看采购明细，调岗后变成无权查看", "access"],
    ["U-H12", "申请撤掉临时权限，今天起不再借调", "access"],
    ["U-H13", "地址写成旧办公室，可以改寄到新楼吗", "delivery"],
    ["U-H14", "设备出库一周，运单一直没有更新", "delivery"],
    ["U-H15", "物流说快递丢失，能否补寄", "delivery"],
    ["U-H16", "两个纸箱只到了一个，另一箱在哪里", "delivery"],
    ["U-H17", "整个团队的周报提交后都在转圈", "tech"],
    ["U-H18", "应用切换语言就退出，重装也没用", "tech"],
    ["U-H19", "请转给办公区负责人，想申请一块白板", "general"],
    ["U-H20", "想咨询新人的入职培训安排", "general"],
    ["U-H21", "能帮我找到采购对接同事吗", "general"],
    ["U-H22", "对公转账后余额少了两次，请查银行流水", "billing"],
    ["U-H23", "提示重复支付且确实划走两笔，现已上传收据", "billing"],
    ["U-H24", "每晚自动归档时页面会闪退", "tech"],
]

if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("请用默认 Python 解释器，不添加 -O 参数。")
    try:
        check()
        demo()
    except (AssertionError, NotImplementedError) as error:
        raise SystemExit(f"还差一步　{error}") from None
