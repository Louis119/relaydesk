"""Optional public model downloader. Never contacts a remote service during app startup."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

MODELS = json.loads(Path(__file__).with_name("mlx_models.json").read_text(encoding="utf-8"))


def valid(file: Path, wanted: str):
    if file.is_symlink() or not file.is_file():
        return False
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == wanted


def urls(item, filename, source):
    path = "onnx/" + filename if filename.endswith(".onnx") else filename
    primary = f"https://huggingface.co/{item['repo']}/resolve/{item['commit']}/{path}"
    ms = f"https://modelscope.cn/models/{item['repo']}/resolve/master/{path}"
    return {"hf": [primary], "modelscope": [ms], "auto": [ms, primary]}[source]


def fetch(url, output, sha):
    """Stream only into a fresh file. A failed or corrupt download cannot replace an existing model."""
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        with urllib.request.urlopen(url, timeout=60) as stream, temp.open("wb") as raw:
            if not stream.geturl().startswith("https://"):
                raise ValueError("拒绝非 HTTPS 下载")
            while data := stream.read(1024 * 1024):
                raw.write(data)
                if raw.tell() > 720 * 1024 * 1024:
                    raise ValueError("超出单文件大小限制")
        if not valid(temp, sha):
            raise ValueError("文件摘要与固定版本不一致")
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)


def prepare(root, key, source, check):
    item = MODELS[key]
    folder = root / key
    if folder.is_symlink():
        raise ValueError("模型目录不能是符号链接")
    if not check:
        folder.mkdir(exist_ok=True, parents=True, mode=0o700)
    ok = True
    for file in item["files"]:
        name, sha = file["name"], file["sha256"]
        output = folder / name
        if not valid(output, sha) and not check:
            if output.exists() or output.is_symlink():
                raise ValueError(f"已有文件校验不符，请先将它移出目录 {output}")
            for url in urls(item, name, source):
                print(f"下载并校验 {key}/{name} · {url.split('/')[2]}", flush=True)
                try:
                    fetch(url, output, sha)
                    break
                except (OSError, ValueError) as exc:
                    print(f"此来源未成功 · {exc}", file=sys.stderr)
        passed = valid(output, sha)
        print("OK" if passed else "缺失或校验不通过", key + "/" + name)
        ok &= passed
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", choices=list(MODELS), nargs="+")
    home = Path(os.getenv("RELAY_HOME", Path.home() / ".relaydesk")).expanduser()
    parser.add_argument("--directory", type=Path, default=home / "models")
    parser.add_argument("--source", choices=["auto", "hf", "modelscope"], default="auto")
    parser.add_argument(
        "--check", action="store_true", help="Verify local files only. Do not download."
    )
    args = parser.parse_args()
    try:
        checks = [
            prepare(args.directory.expanduser(), key, args.source, args.check) for key in args.names
        ]
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if not all(checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
