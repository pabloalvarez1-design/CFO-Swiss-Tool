"""Configuración editable (YAML). Se puede apuntar a otra carpeta con CFO_TOOL_CONFIG."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

DEFAULT_DIR = Path(__file__).parent


def config_dir() -> Path:
    return Path(os.environ.get("CFO_TOOL_CONFIG", DEFAULT_DIR))


@lru_cache(maxsize=None)
def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_yaml(name: str) -> dict:
    custom = config_dir() / name
    path = custom if custom.exists() else DEFAULT_DIR / name
    return _load(str(path))
