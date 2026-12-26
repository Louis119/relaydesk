"""A service desk. Rule ordering is the V1 behavior that experiments can improve."""

from ..contracts import Pack, Procedure, Request
from ..tools import Handover
from . import examples


def mail_export(record: dict) -> Request:
    return Request(ref=record["message_id"], text=record["subject"] + "\n" + record["body"])


def build(store):
    cases, inbox = examples("service")
    return Pack(
        key="service",
        title="企业服务台",
        revision="2026.12.1",
        procedures=(
            Procedure(
                "billing",
                "账务组",
                ("退款", "发票", "重复", "扣款", "账单", "收款", "支付", "开票", "退费", "回款"),
                "FIN-02 / 收付核查",
                ("核对订单号与收支明细", "标记争议金额及对应回执", "交财务复核，保留原账"),
                "实际扣款、收款和票据异常。不含消息重复送达。",
            ),
            Procedure(
                "access",
                "账号组",
                ("权限", "登录", "账号", "密码", "验证码", "账户", "重置", "工号", "授权"),
                "IAM-03 / 访问申请",
                ("核对申请主体与系统", "检查授权范围与有效期", "交权限负责人复核"),
                "身份、口令和访问授权。不得代改权限。",
            ),
            Procedure(
                "delivery",
                "履约组",
                ("快递", "发货", "签收", "物流", "包裹", "配送", "补寄", "退货"),
                "OPS-07 / 履约跟进",
                ("核对物流与履约编号", "查看最新节点及签收凭证", "交履约同事跟进"),
                "发货、物流、签收及退回实物。",
            ),
            Procedure(
                "tech",
                "技术组",
                (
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
                ),
                "SRE-04 / 故障受理",
                (
                    "记录影响范围与首次出现时间",
                    "保存脱敏日志和复现线索",
                    "交技术值班排查，等待修复回执",
                ),
                "功能故障、消息多发和页面异常。保留发生现场。",
            ),
            Procedure(
                "general",
                "综合组",
                ("预约", "咨询", "培训", "建议", "会议室"),
                "GEN-01 / 补全需求",
                ("核对诉求与期限", "补齐信息后由值班人员分派"),
                "一般咨询以及信息不完整的申请。",
            ),
        ),
        default="general",
        urgent=("所有人", "全部用户", "全公司", "全员", "生产中断", "全站", "大面积"),
        tool=Handover(store),
        cases=cases,
        inbox=inbox,
        adapters={"mail_export": mail_export},
        icon="headset",
        example_target="tech",
        example_note="重复的是消息推送，没有实际扣款证据。",
        example_source={
            "source": "mail_export",
            "records": [
                {
                    "message_id": "MAIL-102",
                    "subject": "收到多条提醒",
                    "body": "同一条提醒重复推送了五次。",
                }
            ],
        },
        glossary=(
            "多发",
            "两遍",
            "发送",
            "提醒",
            "配送",
            "无法",
            "不止一次",
            "点击",
            "到账",
            "扣了",
            "退款",
            "收货",
        ),
    )
