# -*- coding: utf-8 -*-
from __future__ import annotations
import json
from pathlib import Path

LOCAL_REL = Path("styleguides") / "guides.local.json"


def local_path(project: Path | None = None) -> Path:
    return (project or Path.cwd()) / LOCAL_REL


def merge(base: dict, local: dict) -> dict:
    out = json.loads(json.dumps(base, ensure_ascii=False))
    for key, value in local.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key].update(value)
        else:
            out[key] = value
    return out


def load_merged(base_path: Path, project: Path | None = None) -> dict:
    base = json.loads(base_path.read_text(encoding="utf-8"))
    lp = local_path(project)
    if not lp.exists():
        return base
    return merge(base, json.loads(lp.read_text(encoding="utf-8")))
