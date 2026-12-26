"""Trusted Python extensions are named at startup, never selected by an uploaded script."""

from __future__ import annotations

from importlib import import_module

from ..contracts import Case, Request
from ..settings import ROOT, Problem


def examples(key: str):
    import json

    root = ROOT / "examples" / key
    cases = json.loads((root / "cases.json").read_text(encoding="utf-8"))
    inbox = json.loads((root / "inbox.json").read_text(encoding="utf-8"))
    return tuple(Case(**v) for v in cases), tuple(Request.model_validate(v) for v in inbox)


class Registry:
    def __init__(self, store):
        from . import engineering, service

        self.packs = {}
        for plugin in [service, engineering]:
            self.add(plugin.build(store))
        if store.cfg.bundle:
            self.add(import_module("extensions." + store.cfg.bundle).build(store))

    def add(self, pack):
        if pack.key in self.packs:
            raise ValueError("重复注册的业务包")
        self.packs[pack.key] = pack

    def get(self, key):
        if key not in self.packs:
            raise Problem("没有安装这个业务包。", 404)
        return self.packs[key]
