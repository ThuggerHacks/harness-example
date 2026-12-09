"""Shared global configuration for the IGCSE Physics marking harness and versions/*.py.

Reads secrets and endpoint overrides from `.env` in the repository root (or environment
variables) so no API keys are stored in source control.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent


def load_env(path: Path = ROOT_DIR / ".env") -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()


def setting(name: str, default: str | None = None) -> str:
    v = os.environ.get(name)
    if v:
        return v
    if default is not None:
        return default
    sys.exit(f"Missing setting {name}: put it in .env or the environment (see .env.example)")


# API endpoints and credentials (loaded from .env / environment)
MARKING_SERVER: str = setting("MARKING_SERVER", "http://102.202.45.215:3000/api")
MARKING_KEY: str = setting("MARKING_KEY")
LLM_URL: str = setting("LLM_URL", "http://10.0.4.15:4000/v1")
LLM_KEY: str = setting("LLM_KEY")

# Model selection and default inference/voting parameters
MODEL: str = setting("MODEL", "qwen3.8-27b")
DEFAULT_TEMPERATURE: float = 0.0
DEFAULT_SAMPLES: int = 1
DEFAULT_MAX_TOKENS: int = 4096
DEFAULT_WORKERS: int = 6

# Optional extra JSON body parameters passed to /chat/completions
EXTRA_LLM_PARAMS: dict = {}
