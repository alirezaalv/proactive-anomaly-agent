"""Load config/settings.yaml and config/playbook.yaml. ROOT is the repository root."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=None)
def load(name: str = "settings") -> dict:
    return yaml.safe_load((ROOT / "config" / f"{name}.yaml").read_text())


def settings() -> dict:
    return load("settings")


def playbook() -> dict:
    return load("playbook")
