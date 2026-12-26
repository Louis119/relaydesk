"""Manage RelayDesk from a checkout. Only standard Python and Docker are required."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCAL_PG = "relaydesk-pg:17-local"


def prepare(env: Path, port: int, mirror: bool, plugin: str):
    if env.exists():
        return False
    if not 1024 <= port <= 65535:
        raise ValueError("请指定 1024–65535 之间的本机端口。")
    if plugin and not re.fullmatch(r"[a-z][a-z0-9_]{0,34}", plugin):
        raise ValueError("插件名只能用小写字母、数字和下划线。")
    values = {
        "RELAY_PORT": str(port),
        "RELAY_DB_PASSWORD": secrets.token_hex(32),
        "RELAY_ADMIN_PASSWORD": secrets.token_hex(32),
        "RELAY_REDIS_PASSWORD": secrets.token_hex(32),
        "RELAY_DEMO": "1",
        "RELAY_BUNDLE": plugin,
        "RELAY_MODEL": "",
        "RELAY_MODEL_URL": "",
    }
    if mirror:
        values.update(
            RELAY_PYPI_INDEX="https://mirrors.aliyun.com/pypi/simple", RELAY_PG_IMAGE=LOCAL_PG
        )
    with os.fdopen(
        os.open(env, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w", encoding="utf-8"
    ) as f:
        for name, value in values.items():
            print(f"{name}={value}", file=f)
    return True


def settings(env):
    items = {}
    for line in env.read_text(encoding="utf-8").splitlines():
        if not line or line.strip().startswith("#"):
            continue
        k, sep, v = line.partition("=")
        if sep:
            items[k.strip()] = v.strip().strip("'\"")
    return items


def synthesize(name, folder=ROOT / "extensions"):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,21}", name) or name in {
        "training",
        "service",
        "engineering",
    }:
        raise ValueError("请用一个新名称，由小写字母开头，可加字母、数字或下划线。")
    sample = (ROOT / "extensions" / "training.py").read_text(encoding="utf-8")
    text = (
        sample.replace('key="training"', f'key="{name}"')
        .replace('key = "teaching"', f'key = "{name}_tool"')
        .replace("teaching_tasks", name + "_tasks")
        .replace("relay-training-v1", f"relay-{name}-v1")
        .replace("教务服务", name + " · 示例流程")
        .replace("教务跟进单", name + " · 待办")
    )
    out = folder / (name + ".py")
    with out.open("x", encoding="utf-8") as f:
        f.write(text)
    return out


def run(*args, quiet=False, check=True):
    return subprocess.run(
        list(map(str, args)),
        cwd=ROOT,
        check=check,
        stdout=subprocess.DEVNULL if quiet else None,
        stderr=subprocess.DEVNULL if quiet else None,
    )


def healthy(url):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url + "/health", timeout=1) as res:
            return json.load(res).get("product") == "relaydesk"
    except (OSError, ValueError, urllib.error.URLError):
        return False


def start_docker():
    if not shutil.which("docker"):
        raise RuntimeError("需要 Docker 与 Compose。也可直接打开 docs 中的离线演练。")
    if run("docker", "info", quiet=True, check=False).returncode == 0:
        return
    if sys.platform in ("darwin", "win32"):
        run("docker", "desktop", "start", "--detach", quiet=True, check=False)
        for _ in range(60):
            if run("docker", "info", quiet=True, check=False).returncode == 0:
                return
            time.sleep(1)
    raise RuntimeError("无法连接 Docker。请检查 Docker Desktop 或 Docker Engine。")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action", choices=["setup", "up", "status", "stop", "verify", "scaffold", "logs", "rebuild"]
    )
    p.add_argument("--env-file", type=Path, default=ROOT / ".env")
    p.add_argument("--project", default="relaydesk")
    p.add_argument("--port", type=int, default=19701)
    p.add_argument(
        "--mirror", action="store_true", help="首次生成配置时使用国内软件源与 Debian PostgreSQL 17"
    )
    p.add_argument("--open", action="store_true")
    p.add_argument("--cached", action="store_true", help="仅在确认已有镜像与源码一致时跳过应用构建")
    p.add_argument("--plugin", default=None, help="新建、启用或额外预检的可信扩展模块名")
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--evaluators", type=int, default=1)
    p.add_argument("--out", type=Path, default=ROOT / "reports" / "local", help="验收报告目录")
    p.add_argument("--full", action="store_true", help="验收时调用已配置的本机模型")
    args = p.parse_args()
    if (
        args.plugin is not None
        and args.plugin
        and not re.fullmatch(r"[a-z][a-z0-9_]{0,34}", args.plugin)
    ):
        p.error("插件名只能用小写字母、数字和下划线。")
    if args.action == "scaffold":
        if not args.plugin:
            p.error("请指定新名称，例如 --plugin partner")
        f = synthesize(args.plugin)
        print("已创建", f)
        print(f"先执行 python3 manage.py verify --plugin {args.plugin} 在临时环境预检")
        print(
            f"修改示例后，在 .env 设置 RELAY_BUNDLE={args.plugin}，再执行 python3 manage.py rebuild"
        )
        return
    env = args.env_file.resolve()
    if (
        not re.fullmatch(r"[a-z][a-z0-9_-]{0,48}", args.project)
        or not 1 <= args.workers <= 12
        or not 1 <= args.evaluators <= 4
    ):
        p.error("请检查项目名、工作进程数 1–12 和回放进程数 1–4。")
    if args.action in ("setup", "up", "verify", "rebuild") and prepare(
        env, args.port, args.mirror, args.plugin if args.plugin is not None else "training"
    ):
        print("已生成本机配置，请保留此文件。禁止上传到代码库。")
    if not env.is_file():
        p.error("请先执行 python3 manage.py setup")
    conf = settings(env)
    if args.action == "setup":
        print("当前配置已就绪。已有配置不会被重写。")
        return
    start_docker()
    prefix = args.project

    def command(project, checks=False):
        return [
            "docker",
            "compose",
            "--env-file",
            str(env),
            "-p",
            project,
            "-f",
            "compose.yaml",
            *(["-f", "compose.verify.yaml"] if checks else []),
        ]

    compose = command(prefix)
    if args.action in ("status", "logs", "stop"):
        run(
            *compose,
            *{"status": ["ps"], "logs": ["logs", "--tail", "80"], "stop": ["stop"]}[args.action],
        )
        return
    if conf.get("RELAY_PG_IMAGE") == LOCAL_PG:
        if run("docker", "image", "inspect", LOCAL_PG, quiet=True, check=False).returncode:
            run("docker", "build", "-t", LOCAL_PG, "postgres")
    if args.action == "verify":
        if not __debug__:
            p.error("请使用默认 Python 解释器验收，不能关闭断言。")
        if shutil.which("node"):
            run("node", "tests/columns.mjs")
        else:
            print("本机没有 Node.js，未运行独立的浏览器表格转换检查。")
        # Only this randomly named ephemeral project is torn down, never the user's stack.
        project = "relaycheck-" + secrets.token_hex(8)
        from scripts.disruption import probe

        test = command(project, True)
        out = args.out.expanduser().resolve()
        if out in (ROOT, ROOT / "reports") or out in ROOT.parents:
            p.error("请另选独立的验收报告目录。")
        out.mkdir(parents=True, exist_ok=True)
        checks_image = project + "-checks:local"
        app_image = project + "-api:local"
        os.environ.update(
            RELAY_IMAGE=app_image,
            RELAY_CHECK_IMAGE=checks_image,
            RELAY_PORT="0",
            RELAY_SCHEMA="outage_lab",
            RELAY_BUNDLE="training",
            RELAY_DEMO="0",
            RELAY_AUTH="",
            RELAY_LEASE="5",
        )
        user = (
            ["--user", f"{os.getuid()}:{os.getgid()}"]
            if hasattr(os, "getuid") and os.getuid()
            else []
        )
        try:
            run(*test, "build", "checks", "api")
            run(*test, "up", "-d", "--wait", "db", "queue")
            run(
                *test,
                "run",
                "--rm",
                "--no-deps",
                "-T",
                *user,
                "--volume",
                str(out) + ":/verify:rw",
                "checks",
                "--out",
                "/verify",
                *(["--full"] if args.full else []),
                *(["--plugin", args.plugin] if args.plugin else []),
            )
            report = probe(test, project, run, ROOT)
            (out / "outage.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            print("临时容器队列中断演练通过", report, flush=True)
        finally:
            run(*test, "down", "--volumes", "--remove-orphans", check=False)
            run("docker", "image", "rm", app_image, checks_image, quiet=True, check=False)
        return
    url = "http://127.0.0.1:" + str(int(os.getenv("RELAY_PORT", conf.get("RELAY_PORT", "19701"))))
    image = conf.get("RELAY_IMAGE", "relaydesk-app:local")
    if (
        args.action == "rebuild"
        or not args.cached
        or run("docker", "image", "inspect", image, quiet=True, check=False).returncode
    ):
        run(*compose, "build", "api")
    run(
        *compose,
        "up",
        "-d",
        "--wait",
        "--no-build",
        "--scale",
        "worker=" + str(args.workers),
        "--scale",
        "evaluator=" + str(args.evaluators),
    )
    if not healthy(url):
        raise RuntimeError("容器已创建，但本机应用检查未通过。请用 logs 查看。")
    print("接力已就绪", url, flush=True)
    if args.open:
        webbrowser.open(url)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print("未完成。", exc, file=sys.stderr)
        raise SystemExit(1) from None
