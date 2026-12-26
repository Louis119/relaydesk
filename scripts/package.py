"""Create a reproducible public source snapshot. No recursion or local settings."""

from __future__ import annotations

import argparse
import hashlib
import re
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Explicit file names keep local plugins, uploads, notes and per-run results out of the release.
FILES = {
    "": """.dockerignore .gitattributes .gitignore Dockerfile Dockerfile.verify README.md compose.dev.yaml
          compose.verify.yaml compose.yaml manage.py pyproject.toml requirements.txt
          requirements-dev.txt uv.lock""",
    "docs": """产品与验收.md 离线演练.html 从一张工单读代码.md 架构与可靠性.md
               二次开发.md 接口与权限.md 部署与复现.md 验收报告.md 模型接入.md
               architecture.svg replay.svg""",
    "examples/service": "boundary.csv cases.json inbox.json request-export.csv archive-export.csv",
    "examples/engineering": "cases.json inbox.json",
    "extensions": "__init__.py training.py",
    "postgres": "01-role.sql Dockerfile start.sh",
    "practice": "__init__.py one_ticket.py start.py",
    "relay": """__init__.py __main__.py api.py casebooks.py connections.py contracts.py evaluate.py
              interface.py jobs.py
              planner.py queries.py queueing.py releases.py settings.py storage.py tools.py""",
    "relay/plugins": "__init__.py engineering.py service.py",
    "relay/sql": "001_init.sql 002_casebooks.sql 003_outbox_delivery.sql",
    "scripts": """__init__.py benchmark.py check.py disruption.py extension.py fixture.py
                 local_mlx.py mlx_models.json models.py package.py preflight.py recovery.py
                 showcase.py trace_lesson.py transcript.py""",
    "reports": """delta.json extension.json model.json outage.json recovery.json strategy.json
                  tests.json transcript.json""",
    "tests": """columns.mjs conftest.py test_api.py test_connections.py test_decision.py test_extension.py test_inputs.py
                test_learning.py test_releases.py test_schedule.py""",
    "web": """app.js cases.js columns.mjs desk.css docs.js evidence.json experiments.js index.html models.js
               mapping.js mark.svg ops.js state.js tasks.js ui.js walk-data.js walk.css
               walk.html walk.js""",
}
PATTERN = re.compile(
    rb"(?i)(?:\bsk-[a-z0-9_-]{18,}|-----BEGIN [A-Z ]*PRIVATE KEY|"
    rb"(?<![a-z])(?:ghp_|github_pat_)[A-Za-z0-9_]{20,}|/Use"
    rb"rs/[^/\n]+/|"
    rb"RELAY_(?:(?:DB|ADMIN|REDIS)_PASSWORD|TOKEN)=[A-Za-z0-9_-]{20,}|"
    rb"(?:postgres(?:ql)?|redis)://[^/\s:]+:[^/\s]+@)"
)


def inputs(root):
    names = sorted(Path(folder, name) for folder, names in FILES.items() for name in names.split())
    if len(names) != len(set(names)):
        raise ValueError("文件列表重复")
    for name in names:
        src = root / name
        if src.resolve() != src or not src.is_file() or not src.is_relative_to(root):
            raise ValueError(f"文件缺失或路径无效　{name}")
        raw = src.read_bytes()
        if PATTERN.search(raw) or b"\0" in raw:
            raise ValueError(f"需要人工检查本地路径、凭据或二进制内容　{name}")
        raw.decode("utf-8")
        yield name.as_posix(), raw


def pack(root, dest):
    if dest.suffix.lower() != ".zip" or dest.is_symlink():
        raise ValueError("输出必须是独立 ZIP 文件")
    rows = list(inputs(root.resolve()))
    manifest = "".join(f"{hashlib.sha256(raw).hexdigest()}  {name}\n" for name, raw in rows)
    rows.append(("SHA256SUMS", manifest.encode()))
    with tempfile.TemporaryDirectory(dir=dest.parent) as directory:
        pending = Path(directory) / "bundle.zip"
        with zipfile.ZipFile(pending, "w") as archive:
            for filename, raw in rows:
                info = zipfile.ZipInfo("relaydesk/" + filename, (2000, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        with zipfile.ZipFile(pending) as check:
            if check.testzip() is not None or len(check.namelist()) != len(rows):
                raise ValueError("压缩包校验失败")
        pending.replace(dest)
    print(dest.name, len(rows), "files", hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT.parent / "接力-源码.zip")
    args = p.parse_args()
    pack(ROOT, args.out)
