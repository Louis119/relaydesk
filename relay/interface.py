"""Add field notes, examples and permission hints to the real FastAPI routes."""

from __future__ import annotations

from typing import Literal

from fastapi.routing import APIRoute
from pydantic import BaseModel


class Decision(BaseModel):
    target: str
    via: Literal["keyword", "default", "model", "patch"]
    evidence: list[str]
    model_status: str
    except_terms: list[str] | None = None
    rule: int | None = None


class Runbook(BaseModel):
    target: str
    label: str
    priority: str
    urgent: list[str]
    doc: str
    edition: str
    steps: list[str]
    scope: str
    tool: str
    destination: str


class PreviewResult(BaseModel):
    preview: Literal[True]
    pack: str
    policy: int
    decision: Decision
    procedure: Runbook
    model: str
    prompt: str
    calls: int
    model_ms: int
    fallback: bool
    signature: str


# Each entry describes one handler. Paths, verbs and request fields come from FastAPI.
REFERENCE = {
    "providers": (
        "模型 API",
        "列出模型服务",
        "所有角色",
        "查询可选模型、固定请求目标和测试文本。响应不含 API Key。",
    ),
    "probe": (
        "模型 API",
        "测试模型连接",
        "提交人、复核人或开发者",
        "只发送固定测试文本。云端需通过 X-Model-Key 提供所选服务商的密钥，每次调用可能计费。",
    ),
    "advise": (
        "模型 API",
        "取得一次分流建议",
        "提交人、复核人或开发者",
        "仅在明确同意后调用。将脱敏正文、组名和职责发送给所选模型。云端需 X-Model-Key，每次调用可能计费。不会创建任务或写入交接单。",
    ),
    "preview": (
        "分流与接单",
        "试算一条请求",
        "提交人、复核人或开发者",
        "按当前策略计算一条建议，返回处理组、命中依据、流程文档和步骤。不会新建任务、写交接单或收录反馈。",
    ),
    "submit": (
        "分流与接单",
        "批量预检或接单",
        "提交人或复核人",
        "preview=true 只检查输入和脱敏结果。正式提交会按来源编号去重，返回 rows 中的任务 id。每批最多 250 条。",
    ),
    "listing": (
        "分流与接单",
        "搜索工单或回放",
        "所有角色",
        "kind 默认为 task，可改成 replay。q 匹配来源编号或正文。用 limit 与 offset 分页读取 rows 和 total。",
    ),
    "get": (
        "分流与接单",
        "查询进度与轨迹",
        "所有角色",
        "job 使用任务 id。检查 state、phase、rev、plan、events 和 result。回放完成后还需检查 result.passed。",
    ),
    "review": (
        "复核与交接",
        "批准、改派或驳回",
        "复核人",
        "按任务详情的最新 rev 提交。批准后异步写入交接清单。改派需说明原因，learn=true 会收录人工判断。",
    ),
    "manual": (
        "复核与交接",
        "重试或取消",
        "按任务阶段授权",
        "op 取 retry 或 cancel。普通请求需复核人或提交人，交接重试需复核人，回放需开发者。批准后的交接不可取消。",
    ),
    "deliveries": (
        "复核与交接",
        "查询交接回执",
        "所有角色",
        "分页查询 rows，核对回执编号及是否完成核验。回放任务不会生成回执。",
    ),
    "export": (
        "复核与交接",
        "导出交接 CSV",
        "提交人或复核人",
        "按当前空间和业务包返回 UTF-8 CSV。核验列为“是”才表示任务已核对完成。",
    ),
    "ideas": (
        "策略与回放",
        "取得候选条件",
        "复核人或开发者",
        "使用已收录人工判断的工单 id。返回 items、焦点案例和当前策略轮次 epoch。",
    ),
    "versions": (
        "策略与回放",
        "查看版本与反馈",
        "所有角色",
        "head.active 指向在用版本，head.epoch 表示当前轮次。另含历史发布记录与已收录的反馈。",
    ),
    "rerun": (
        "策略与回放",
        "发起回放",
        "开发者",
        "ref 对回放去重，epoch 从版本接口读取。提交候选条件或用 audit=true 复查已发布版本。返回异步任务 id。",
    ),
    "publish": (
        "策略与回放",
        "发布候选版本",
        "开发者",
        "job 必须是通过评测的候选回放。服务端复查轮次、样本快照与退化项，返回 active 和新 epoch。",
    ),
    "rollback": (
        "策略与回放",
        "切回旧版本",
        "开发者",
        "target 指向更早的版本。影响后续工单，不撤销已完成的交接。",
    ),
    "case_template": (
        "历史案例",
        "下载案例样表",
        "开发者",
        "返回包含编号、内容和正确组的 CSV 文本。",
    ),
    "datasets": (
        "历史案例",
        "查看样本与变更历史",
        "开发者",
        "按业务包查询已导入样本、当前案例库版本和变更记录。",
    ),
    "import_cases": (
        "历史案例",
        "导入或恢复案例",
        "开发者",
        "先提交 csv_text 或 restore 预览。确认后用相同内容、preview_id 和说明 note 再次提交。",
    ),
    "info": (
        "系统与监控",
        "读取身份与业务包",
        "所有角色",
        "返回 space、role、可用业务包 packs、数据来源、处理流程及模型名称。",
    ),
    "health": (
        "系统与监控",
        "检查服务",
        "无需认证",
        "检查 HTTP 服务和 PostgreSQL 能否响应。队列状态请看运行监控。",
    ),
    "summary": (
        "系统与监控",
        "查询队列概览",
        "所有角色",
        "返回各阶段的任务统计、在用版本、标签修订号及最新事件序号。",
    ),
    "ops": (
        "系统与监控",
        "查看运行状态",
        "所有角色",
        "返回队列健康状态、进程心跳、积压统计和近期事件。",
    ),
    "metrics": (
        "系统与监控",
        "导出运行指标",
        "开发者",
        "返回 Prometheus 文本，包含 relay_jobs 和 relay_stream_up。",
    ),
}
EXAMPLES = {
    "probe": {"provider": "deepseek", "model": "deepseek-flash"},
    "advise": {"provider": "deepseek", "model": "deepseek-flash", "text": "同一条提醒推送了五遍。"},
    "preview": {"text": "同一条提醒被重复推送了五遍，我只点了一次发送。"},
    "submit": {
        "records": [{"ref": "API-012", "text": "同一条提醒被重复推送了五遍。"}],
        "preview": True,
    },
    "review": {
        "rev": 2,
        "action": "approve",
        "target": "tech",
        "note": "核对后确认是推送问题",
        "learn": True,
    },
    "manual": {"rev": 2},
    "import_cases": {"csv_text": "编号,内容,正确组\nCASE-901,页面刷新后多次推送,tech\n"},
    "rerun": {
        "ref": "TEST-012",
        "epoch": 1,
        "patch": {"terms": ["重复", "推送"], "target": "tech"},
    },
    "publish": {"epoch": 1, "note": "已逐项复核改动"},
    "rollback": {"target": 1, "epoch": 2, "note": "恢复到前一版本"},
}
ERRORS = {
    "401": "缺少有效令牌",
    "403": "操作或来源未获授权",
    "404": "记录或业务包不存在",
    "409": "版本过期、编号冲突或发布条件不满足",
    "411": "缺少请求体长度",
    "413": "请求超过 1 MiB",
    "415": "请使用 application/json",
    "422": "请求内容无效",
    "502": "模型服务未能返回有效结果",
    "503": "数据服务暂不可用",
    "504": "模型服务请求超时",
}


def install(app):
    """One catalog drives the downloadable spec and the in-app console."""
    handlers = [r for r in app.routes if isinstance(r, APIRoute) and r.include_in_schema]
    if {r.name for r in handlers} != REFERENCE.keys():
        raise RuntimeError("请同步接口说明与 HTTP 路由。")
    document = app.openapi()
    document["info"]["description"] = (
        "企业请求分流、审批交接和历史回放。默认只监听本机，使用 X-Workspace 选择空间。"
        "启用 RELAY_AUTH 后必须使用个人 Bearer 令牌，空间由身份决定。"
        "POST 使用 application/json，单次请求体上限 1 MiB。"
    )
    components = document["components"]
    components["securitySchemes"] = {
        "RelayToken": {
            "type": "http",
            "scheme": "bearer",
            "description": "仅当部署配置了 RELAY_AUTH 时需要。",
        }
    }
    schemas = components["schemas"]
    schemas["RequestProblem"] = {
        "type": "object",
        "required": ["detail"],
        "properties": {"detail": {"type": "string"}},
    }
    for name in ("HTTPValidationError", "ValidationError"):
        schemas.pop(name, None)
    for route in handlers:
        name = route.name
        method = next(iter(route.methods)).lower()
        entry = document["paths"][route.path_format][method]
        topic, title, role, desc = REFERENCE[name]
        entry.update(summary=title, tags=[topic], description=desc, operationId=name)
        entry["x-role"] = role
        responses = entry["responses"]
        responses["200"]["description"] = title
        if name == "export":
            responses["200"]["content"] = {"text/csv": {"schema": {"type": "string"}}}
        if name != "health":
            entry["security"] = [{}, {"RelayToken": []}]
            entry.setdefault("parameters", []).append(
                {
                    "name": "X-Workspace",
                    "in": "header",
                    "required": False,
                    "description": "本机单人模式可选。令牌模式自动忽略此字段。",
                    "schema": {"type": "string", "enum": ["mine", "demo"], "default": "demo"},
                }
            )
        if name in ("probe", "advise"):
            entry["parameters"].append(
                {
                    "name": "X-Model-Key",
                    "in": "header",
                    "required": False,
                    "description": "仅云端请求需要。只传所选服务商密钥，不加 Bearer 前缀。本机模型请省略。",
                    "schema": {"type": "string", "format": "password", "writeOnly": True},
                }
            )
        if name in EXAMPLES:
            entry["requestBody"]["content"]["application/json"]["example"] = EXAMPLES[name]
        for code in ERRORS:
            if code in {"502", "504"} and name not in ("probe", "advise"):
                continue
            if (name == "health" and code != "503") or (
                method == "get" and code in ("411", "413", "415")
            ):
                continue
            responses[code] = {"$ref": "#/components/responses/Problem" + code}
    components["responses"] = {
        "Problem" + code: {
            "description": msg,
            "content": {
                "application/json": {
                    "schema": {"$ref": "#/components/schemas/RequestProblem"},
                    "example": {"detail": msg},
                }
            },
        }
        for code, msg in ERRORS.items()
    }
    app.openapi_schema = document
