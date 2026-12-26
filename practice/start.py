"""Create a standalone exercise with the same data and built-in checks as one_ticket.py."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HINTS = {
    "route": "先写两个 for 循环，再判断 required 和 excluded。参考 planner.py。",
    "handover": "用 book[number] 记住组和文档。组名键为 team，文档键为 document。",
    "replay": "返回 before, after, wins, losses。前两个是分数，后两个是编号列表。",
}


def starter(source):
    lines = source.splitlines()
    for fn in reversed(ast.parse(source).body):
        if isinstance(fn, ast.FunctionDef) and fn.name in HINTS:
            replacement = [
                "    # " + HINTS[fn.name],
                "    # 把下面这行换成你的写法，保存后再运行这个文件。",
                "    pass",
            ]
            lines[fn.body[1].lineno - 1 : fn.end_lineno] = replacement
    return "\n".join(lines).replace("one_ticket.py", "my_agent.py") + "\n"


def create(out):
    text = starter((ROOT / "one_ticket.py").read_text(encoding="utf-8"))
    with out.open("x", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    try:
        create(ROOT / "my_agent.py")
    except FileExistsError:
        raise SystemExit("练习文件已经存在，保留原文件。") from None
    print("打开 practice/my_agent.py，试着补完 route() 的函数体。")
    print("每写好一部分，运行 python3 practice/my_agent.py 查看提示。")
