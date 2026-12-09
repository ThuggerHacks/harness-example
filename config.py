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


# ------------------------------------------------------------------
# Endpoints & credentials (loaded from .env / environment)
# ------------------------------------------------------------------
MARKING_SERVER: str = setting("MARKING_SERVER", "http://102.202.45.215:3000/api")
MARKING_KEY: str = setting("MARKING_KEY")
LLM_URL: str = setting("LLM_URL", "http://10.0.4.15:4000/v1")
LLM_KEY: str = setting("LLM_KEY")

# ------------------------------------------------------------------
# Run & dataset configuration (POST /runs)
# ------------------------------------------------------------------
HARNESS_NAME: str = "harnesses/per-line-routed"   # Name reported on the leaderboard/dashboard
DATASET_VERSION: int | None = None                # None = latest version; set int (e.g. 1, 2) to pin
SPLIT: str = "open"                               # "open" or "hidden"
USED_MARKING_SCHEME: bool = True                  # harness.py marks against the scheme; keep True
NOTES: str = ""                                   # Optional free-text notes shown on the dashboard
RUN_EXTRA: dict = {}                              # Optional extra metadata dict sent as `extra`

# ------------------------------------------------------------------
# Answer selection & filtering (GET /answers, GET /answers/{id})
# ------------------------------------------------------------------
QUESTION_ID: str | None = None                    # e.g. "dens-002", or None for all questions
ANSWER_ID: str | None = None                      # e.g. "dens-002-a05" (fetches single answer)
TAG: str | None = None                            # Filter answers by tag
SOURCE: str | None = None                         # "synthetic", "real", or None for both
LIMIT: int | None = None                          # Cap total answers marked (e.g. 5), or None for all
PAGE_SIZE: int = 100                              # Answers fetched per page (max 500)
CUSTOM_ANSWERS: list[dict] = [                    # Optional customAnswer entries to also mark
    # {"questionId": "dens-001", "lines": {"b": "density = mass / volume = 50 / 20 = 2.5 g/cm3"}},
]

# ------------------------------------------------------------------
# Model & decoding parameters
# ------------------------------------------------------------------
MODEL: str = setting("MODEL", "qwen3.8-27b")
DEFAULT_TEMPERATURE: float = 0.0
DEFAULT_SAMPLES: int = 1
DEFAULT_MAX_TOKENS: int = 4096
EXTRA_LLM_PARAMS: dict = {}                       # Optional extra /chat/completions JSON fields

# ------------------------------------------------------------------
# Execution, retries & lifecycle
# ------------------------------------------------------------------
DEFAULT_WORKERS: int = 6
DEFAULT_REPEAT: int = 1
NO_CLOSE: bool = False                            # True leaves the server run open after submitting
DRY_RUN: bool = False                             # True marks locally and prints without creating a run
API_TIMEOUT: int = 60
LLM_TIMEOUT: int = 600
API_RETRIES: int = 3
LLM_RETRIES: int = 3
