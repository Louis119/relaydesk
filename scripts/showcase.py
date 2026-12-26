"""Build both the offline lesson and the browser-readable snippets from tracked sources."""

from __future__ import annotations

import argparse
import ast
import io
import json
import keyword
import re
import tokenize
from itertools import combinations
from pathlib import Path

from practice.start import starter
from relay.contracts import Policy
from relay.plugins import service
from relay.settings import ROOT
from scripts.benchmark import boundary, run, samples
from scripts.trace_lesson import examples as trace_examples

WEB = ROOT / "web"
DOCS = ROOT / "docs"
SNIPPETS = {
    "practice_route": ("practice/one_ticket", "route", "return team"),
    "practice_handover": ("practice/one_ticket", "handover", "book[number] = record"),
    "practice_replay": ("practice/one_ticket", "replay", "if was and not correct"),
    "receive": ("relay/api", "submit", "jobs.intake"),
    "schema": ("relay/contracts", "Request", "ref: str"),
    "intake": ("relay/jobs", "intake", "requests = decode"),
    "insert": ("relay/jobs", "insert", "stage(db, job)"),
    "stage": ("relay/storage", "stage", "INSERT INTO outbox"),
    "dispatch": ("relay/queueing", "dispatch", "pipe.xadd"),
    "claim": ("relay/queueing", "claim", "WHERE id=%s AND generation"),
    "read": ("relay/queueing", "read", "xreadgroup"),
    "classify": ("relay/planner", "normal_rule", "return route.key, cue"),
    "route": ("relay/planner", "decide", "if matches"),
    "sop": ("relay/planner", "procedure", "route = pack.procedure"),
    "approve": ("relay/jobs", "review", "procedure_data = procedure"),
    "stamp": ("relay/jobs", "review", "phase='commit'"),
    "commit": ("relay/tools", "commit", "pack.tool.put"),
    "dedupe": ("relay/tools", "put", "ON CONFLICT(token)"),
    "compare": ("relay/evaluate", "compare", "right = decide"),
    "gate": ("relay/evaluate", "compare", 'if counts["loss"]'),
    "guard": ("relay/releases", "guard", 'current["labels_rev"]'),
    "publish": ("relay/releases", "advance", "epoch=epoch+1"),
    "propose": ("relay/planner", "propose", '== "reference"'),
    "narrow": ("relay/planner", "narrow", "best = max"),
    "match": ("relay/planner", "matches", "not any"),
    "fence": ("relay/queueing", "fenced", "lease_token=%s"),
    "reap": ("relay/queueing", "reap", "lease_until<=now()"),
    "crash": ("scripts/recovery", "crash_on_write", "os._exit(87)"),
    "model": ("relay/planner", "decide", 'if policy.engine == "model"'),
    "choose": ("relay/planner", "choose", "answer = mapping.get"),
    "mail": ("relay/plugins/service", "mail_export", "return Request"),
    "issue": ("relay/plugins/engineering", "issue_export", "return Request"),
    "course": ("extensions/training", "from_school", "return Request"),
    "teach": ("extensions/training", "put", "ON CONFLICT(token)"),
}


def snippet(module, name, marker):
    filename = module + ".py"
    source = (ROOT / filename).read_text(encoding="utf-8")
    nodes = [
        n
        for n in ast.walk(ast.parse(source))
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name
    ]
    if len(nodes) != 1:
        raise ValueError((filename, name))
    node = nodes[0]
    start = node.lineno
    if node.decorator_list:
        start = node.decorator_list[0].lineno
    lines = source.splitlines()[start - 1 : node.end_lineno]
    focus = next(i for i, line in enumerate(lines) if marker in line)
    # Character spans only. Source is escaped by the UI before adding syntax highlighting.
    highlights = [[] for _ in lines]
    for token in tokenize.generate_tokens(io.StringIO("\n".join(lines) + "\n").readline):
        token_type = {
            tokenize.COMMENT: "comment",
            tokenize.NUMBER: "num",
            tokenize.STRING: "str",
        }.get(token.type)
        if token.type == tokenize.NAME and keyword.iskeyword(token.string):
            token_type = "kw"
        if not token_type:
            continue
        a, x = token.start
        b, y = token.end
        for line in range(a, b + 1):
            highlights[line - 1].append(
                [x if line == a else 0, y if line == b else len(lines[line - 1]), token_type]
            )
    return dict(file=filename, name=name, start=start, focus=focus, lines=lines, tokens=highlights)


def read(name):
    return json.loads((ROOT / "reports" / (name + ".json")).read_text(encoding="utf-8"))


def counterfactual(data):
    desk = service.build(None)
    observed = data["lessons"]["service"]
    corpus = samples(desk) + boundary(desk) + [observed["request"]]
    policy = Policy.model_validate(observed["trials"][1]["candidate"])
    draft = data["extra"]["challenged"]["proposal"]["patch"]
    options = draft["unless"]
    results = {}
    for width in range(len(options) + 1):
        for omit in combinations(range(len(options)), width):
            after = Policy(patches=[{**draft, "unless": [options[i] for i in omit]}])
            report = run(desk, corpus, after, observed["request"]["id"], old=policy)
            results["".join(str(i) for i in omit)] = {
                k: report[k] for k in ("wins", "losses", "passed", "remaining_errors")
            }
            results["".join(str(i) for i in omit)]["correct"] = report["after"]["correct"]
    return results


def content():
    data = {k: read(k) for k in ("strategy", "transcript", "recovery", "outage", "model", "tests")}
    lesson = (ROOT / "practice" / "one_ticket.py").read_text(encoding="utf-8")
    data["practice"] = {"solution": lesson, "starter": starter(lesson)}
    data["frames"] = trace_examples()
    data["choices"] = counterfactual(data["strategy"])
    data["snips"] = {key: snippet(*spec) for key, spec in SNIPPETS.items()}
    desk = data["strategy"]["lessons"]["service"]
    assert data["transcript"]["source"]["text"] == desk["request"]["text"]
    assert data["transcript"]["trials"][-1]["correct"] == data["choices"]["012"]["correct"]
    return data


def build():
    raw = json.dumps(content(), ensure_ascii=False, separators=(",", ":"))
    payload = (
        "const relayLesson = "
        + raw.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        + "\n"
    )
    page = (WEB / "walk.html").read_text(encoding="utf-8")
    css = (WEB / "walk.css").read_text(encoding="utf-8")
    js = (WEB / "walk.js").read_text(encoding="utf-8")
    assert "</script" not in js.lower() and "</style" not in css.lower()
    page = re.sub(
        '<link rel="stylesheet" href="walk.css" */?>', lambda _: "<style>" + css + "</style>", page
    )
    page = re.sub(r'(?m)^ *<script src="walk(?:-data)?\.js" defer></script>\n', "", page)
    page = page.replace("<body>", '<body data-standalone="true">')
    page = page.replace(
        "</body>", "<script>" + payload + "</script><script>" + js + "</script></body>"
    )
    assert "<style>" in page and not re.search(
        r'(?:src|href)="(?!#|data:)', page.partition("<script>")[0]
    )
    return payload, page


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--copy", type=Path)
    args = p.parse_args()
    payload, page = build()
    files = {WEB / "walk-data.js": payload, DOCS / "离线演练.html": page}
    if args.copy:
        files[args.copy] = page
    for file, text in files.items():
        if args.check:
            if file.read_text(encoding="utf-8") != text:
                raise SystemExit(f"讲解内容已变动，需重新生成 {file.name}")
        else:
            file.write_text(text, encoding="utf-8")
        print(file.name, len(text.encode("utf-8")))


if __name__ == "__main__":
    main()
