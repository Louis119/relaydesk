"""Drop-in example. A teaching service exports class feedback, not generic tickets."""

from relay.contracts import Case, Delivery, Pack, Procedure, Request
from relay.settings import uid


def from_school(row):
    """A connector converts only the fields needed by the workflow."""
    return Request(ref=row["request_no"], text=row["course"] + " / " + row["feedback"])


class TeachingQueue:
    """Example of a downstream application that owns a different table and receipt format."""

    key = "teaching"
    title = "教务跟进单"

    def __init__(self, store):
        self.store = store
        with store.tx() as db:
            db.execute("SELECT pg_advisory_xact_lock(hashtext('relay-training-v1'))")
            db.execute("""CREATE TABLE IF NOT EXISTS teaching_tasks (
                 token text PRIMARY KEY, receipt text NOT NULL UNIQUE,
                 fingerprint text NOT NULL, team text NOT NULL, issue text NOT NULL
            )""")

    def lookup(self, item: Delivery):
        with self.store.tx() as db:
            returned = db.execute(
                "SELECT receipt,fingerprint FROM teaching_tasks WHERE token=%s", (item.token,)
            ).fetchone()
        return {**returned, "tool": self.key} if returned else None

    def put(self, item: Delivery):
        with self.store.tx() as db:
            db.execute(
                """INSERT INTO teaching_tasks(token,receipt,fingerprint,team,issue)
                         VALUES(%s,%s,%s,%s,%s) ON CONFLICT(token) DO NOTHING""",
                (
                    item.token,
                    uid("EDU"),
                    item.fingerprint,
                    item.content["label"],
                    item.content["text"],
                ),
            )
        return self.lookup(item)


def build(store):
    return definition(TeachingQueue(store))


def definition(tool):
    sample = {
        "request_no": "EDU-001",
        "course": "编程入门",
        "feedback": "调课后系统重复扣课时，帮我核对记录。",
    }
    return Pack(
        key="training",
        title="教务服务",
        revision="1.0",
        icon="book",
        procedures=(
            Procedure(
                "schedule",
                "排课组",
                ("调课", "换班", "排课"),
                "EDU-01 / 排班",
                ("核对原课次", "确认可选场次", "请教务确认变更"),
                "安排或更换课次，不处理课时余额。",
            ),
            Procedure(
                "credits",
                "课时组",
                ("扣课时", "课时", "余额"),
                "EDU-02 / 核对课时",
                ("核对签到", "比对扣课与冲销记录", "提交复核，保留原台账"),
                "处理课时记录差异，不直接更改余额。",
            ),
            Procedure(
                "desk",
                "教务前台",
                ("咨询", "试听"),
                "EDU-03 / 咨询",
                ("确认课程", "登记需求"),
                "信息咨询或需补充材料。",
            ),
        ),
        default="desk",
        urgent=("全校", "全部班级"),
        tool=tool,
        cases=(
            Case("R1", "希望把明天的调课排到周五", "schedule"),
            Case("R2", "请核查上周扣课时的记录", "credits"),
            Case("R3", "课程试听在哪里申请", "desk"),
            Case("R4", "请问如何换班", "schedule", "guard"),
            Case("R5", "我的课时余额少了一节", "credits", "guard"),
            Case("R6", "想咨询上课地点", "desk", "guard"),
        ),
        inbox=(from_school(sample), Request(ref="EDU-002", text="绘画班希望换班到周六。")),
        adapters={"school": from_school},
        example_target="credits",
        example_note="调课是背景，需要核查的是扣课记录。",
        example_source={"source": "school", "records": [sample]},
    )
