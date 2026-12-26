"""Snapshot a few hand-picked invocations of the dependency-free practice module."""

from __future__ import annotations

import inspect
import json
import sys

from practice import one_ticket as lesson


def observe(fn, args, keys):
    """Record only explicitly recognized local variables from one function in one module."""
    frames = []
    origin = inspect.getsourcelines(fn)[1]
    previous = sys.gettrace()

    def trace(frame, event, value):
        if frame.f_code is not fn.__code__:
            return None
        if event in ("line", "return"):
            state = {k: frame.f_locals[k] for k in keys if k in frame.f_locals}
            if event == "return":
                state["return"] = value
            frames.append(dict(focus=frame.f_lineno - origin, values=json.loads(json.dumps(state))))
        return trace

    try:
        sys.settrace(trace)
        fn(*args)
    finally:
        sys.settrace(previous)
    return frames


def examples():
    ref, text, _ = lesson.FEEDBACK
    saved = {}
    lesson.handover(saved, ref, "tech")
    rows = [("a", "重复推送", "tech"), ("b", "重复扣款", "billing")]
    route_keys = ["text", "required", "excluded", "team", "word"]
    commit_keys = ["number", "approved", "team", "record", "book"]
    replay_keys = [
        "number",
        "text",
        "target",
        "was",
        "correct",
        "before",
        "after",
        "wins",
        "losses",
    ]
    return [
        [
            observe(lesson.route, (text, lesson.V1), route_keys),
            observe(lesson.route, (text, lesson.B), route_keys),
            observe(lesson.route, ("发票重复推送", lesson.C), route_keys),
        ],
        [
            observe(lesson.handover, ({}, ref, None), commit_keys),
            observe(lesson.handover, ({}, ref, "tech"), commit_keys),
            observe(lesson.handover, (saved, ref, "tech"), commit_keys),
        ],
        [
            observe(lesson.replay, (rows, lesson.V1, lesson.A), replay_keys),
            observe(lesson.replay, (rows, lesson.V1, lesson.B), replay_keys),
        ],
    ]
