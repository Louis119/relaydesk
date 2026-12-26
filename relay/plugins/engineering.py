"""The second workflow uses another source format, playbooks, labels and destination."""

from ..contracts import Pack, Procedure, Request
from ..tools import Backlog
from . import examples


def issue_export(row: dict) -> Request:
    return Request(ref=row["key"], text=row["title"] + " / " + row["steps"])


def build(store):
    cases, inbox = examples("engineering")
    return Pack(
        key="engineering",
        title="研发缺陷",
        revision="2026.12.1",
        procedures=(
            Procedure(
                "client",
                "客户端",
                (
                    "界面",
                    "按钮",
                    "颜色",
                    "样式",
                    "滚动",
                    "显示",
                    "图标",
                    "排版",
                    "页面",
                    "遮挡",
                    "横屏",
                ),
                "WEB-08 / 界面复现",
                ("登记设备与浏览器", "录入复现路径与预期结果", "提交前端任务板"),
                "布局、可见性与交互异常。",
            ),
            Procedure(
                "api",
                "接口服务",
                (
                    "接口",
                    "超时",
                    "响应",
                    "500",
                    "503",
                    "下载",
                    "请求",
                    "网关",
                    "队列",
                    "回调",
                    "服务端",
                ),
                "API-05 / 接口排查",
                ("标记调用时段与请求标识", "记录错误状态与重试情况", "创建服务端缺陷单"),
                "后台接口错误、超时及队列堆积。",
            ),
            Procedure(
                "data",
                "数据平台",
                ("数据", "报表", "统计", "合计", "指标", "同步", "分区", "数仓", "行数"),
                "DATA-09 / 口径核对",
                (
                    "记录样例分区与时间范围",
                    "核对来源、聚合口径和期望值",
                    "登记数据问题并附对照样例",
                ),
                "报表统计、数据同步和口径差异。",
            ),
            Procedure(
                "triage",
                "待定位",
                ("改进", "想法", "建议"),
                "DEV-01 / 收集复现",
                ("补充版本号与环境", "区分需求与可复现缺陷", "等待研发值班确认"),
                "尚无稳定复现路径的反馈或产品建议。",
            ),
        ),
        default="triage",
        urgent=("生产", "全量", "所有用户", "阻塞发布", "全部失败"),
        tool=Backlog(store),
        cases=cases,
        inbox=inbox,
        adapters={"issue_export": issue_export},
        icon="code",
        example_target="api",
        example_note="按钮只是入口，后台接口返回了 500。",
        example_source={
            "source": "issue_export",
            "records": [
                {"key": "ISS-18", "title": "保存数据失败", "steps": "点击按钮，接口返回 500。"}
            ],
        },
        glossary=("请求", "报错", "上传", "超时", "对齐", "显示", "横屏", "数字"),
    )
