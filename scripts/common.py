"""配置、路径、日志工具 - 所有脚本共用"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import yaml
from dotenv import load_dotenv
from rich.logging import RichHandler

# ---------- 路径 ----------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets"
EPISODES_DIR = PROJECT_ROOT / "episodes"
OUTPUT_DIR = PROJECT_ROOT / "output"
WORKFLOWS_DIR = PROJECT_ROOT / "workflows"


def episode_dir(episode_id: str) -> Path:
    """某集所有产物的输出根目录"""
    d = OUTPUT_DIR / episode_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "keyframes").mkdir(exist_ok=True)
    (d / "voice").mkdir(exist_ok=True)
    return d


# ---------- 配置 ----------

ENV_PATH = Path.home() / ".aimanju.env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv(PROJECT_ROOT / ".env")  # fallback


@dataclass
class LLMConfig:
    api_key: str
    base_url: str
    model: str

    @classmethod
    def from_env(cls, provider: str = "deepseek") -> "LLMConfig":
        prefix = provider.upper()
        api_key = os.getenv(f"{prefix}_API_KEY")
        if not api_key:
            raise RuntimeError(
                f"Missing {prefix}_API_KEY. Copy .env.example to ~/.aimanju.env and fill in."
            )
        return cls(
            api_key=api_key,
            base_url=os.getenv(f"{prefix}_BASE_URL", ""),
            model=os.getenv(f"{prefix}_MODEL", ""),
        )


@dataclass
class ComfyConfig:
    host: str = os.getenv("COMFY_HOST", "127.0.0.1")
    port: int = int(os.getenv("COMFY_PORT", "8188"))

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"


# ---------- 剧本加载 ----------

def load_episode(episode_id: str) -> dict:
    yaml_path = EPISODES_DIR / f"{episode_id}.yaml"
    if not yaml_path.exists():
        raise FileNotFoundError(f"Episode not found: {yaml_path}")
    with yaml_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def save_episode(episode_id: str, data: dict) -> Path:
    EPISODES_DIR.mkdir(exist_ok=True)
    yaml_path = EPISODES_DIR / f"{episode_id}.yaml"
    with yaml_path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False, width=80)
    return yaml_path


# ---------- 日志 ----------

def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(level)
    handler = RichHandler(rich_tracebacks=True, show_time=True, show_path=False)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


# ---------- 校验 ----------

def require_file(path: Path | str, hint: str = "") -> Path:
    p = Path(path)
    if not p.exists():
        msg = f"Required file missing: {p}"
        if hint:
            msg += f"\n  hint: {hint}"
        raise FileNotFoundError(msg)
    return p
