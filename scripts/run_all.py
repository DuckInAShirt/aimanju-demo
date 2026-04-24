"""run_all.py - 一键编排：小说 → 关键帧 → TTS → 字幕 → 合成

用法：
    python scripts/run_all.py --topic "系统流·SSS级觉醒" --episode ep01
    python scripts/run_all.py --episode ep01 --mock --skip-keyframes   # Mac 开发，跳过需要 GPU 的步骤
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from common import episode_dir, get_logger, PROJECT_ROOT

log = get_logger("run_all")


def run_stage(name: str, cmd: list[str]) -> float:
    """运行单个子进程阶段，返回耗时（秒）."""
    t0 = time.perf_counter()
    log.info(f"\n{'=' * 20} [{name}] {'=' * 20}")
    log.info(f"command: {' '.join(cmd)}")

    result = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    elapsed = time.perf_counter() - t0

    if result.returncode != 0:
        log.error(f"[{name}] failed after {elapsed:.1f}s (exit code {result.returncode})")
        log.error(f"To retry manually:\n  {' '.join(cmd)}")
        raise SystemExit(result.returncode)

    log.info(f"[{name}] completed in {elapsed:.1f}s")
    return elapsed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", default="系统流·SSS级觉醒", help="小说题材")
    ap.add_argument("--from-file", default="", help="从本地 txt 读小说（跳过生成）")
    ap.add_argument("--episode", default="ep01", help="分集 id")
    ap.add_argument("--skip-novel", action="store_true", help="跳过 02_gen_novel")
    ap.add_argument("--skip-keyframes", action="store_true", help="跳过 03_gen_keyframes（需要 ComfyUI）")
    ap.add_argument("--skip-tts", action="store_true", help="跳过 04_tts")
    ap.add_argument("--skip-subtitle", action="store_true", help="跳过 05_align_subtitle")
    ap.add_argument("--skip-compose", action="store_true", help="跳过 06_compose")
    ap.add_argument("--mock", action="store_true", help="04/05 使用 mock 模式（无 GPU/Mac 开发）")
    args = ap.parse_args()

    python = sys.executable
    episode_id = args.episode
    timings: dict[str, float] = {}

    # Stage 1: 小说 + 分镜
    if not args.skip_novel:
        cmd = [python, str(PROJECT_ROOT / "scripts" / "02_gen_novel.py"), "--episode", episode_id]
        if args.mock:
            cmd.append("--mock")
        elif args.from_file:
            cmd += ["--from-file", args.from_file]
        else:
            cmd += ["--topic", args.topic]
        timings["novel"] = run_stage("novel", cmd)

    # Stage 2: 关键帧
    if not args.skip_keyframes:
        cmd = [python, str(PROJECT_ROOT / "scripts" / "03_gen_keyframes.py"), "--episode", episode_id]
        timings["keyframes"] = run_stage("keyframes", cmd)

    # Stage 3: TTS
    if not args.skip_tts:
        cmd = [python, str(PROJECT_ROOT / "scripts" / "04_tts.py"), "--episode", episode_id]
        if args.mock:
            cmd.append("--mock")
        timings["tts"] = run_stage("tts", cmd)

    # Stage 4: 字幕对齐
    if not args.skip_subtitle:
        cmd = [python, str(PROJECT_ROOT / "scripts" / "05_align_subtitle.py"), "--episode", episode_id]
        if args.mock:
            cmd.append("--mock")
        timings["subtitle"] = run_stage("subtitle", cmd)

    # Stage 5: 合成
    if not args.skip_compose:
        cmd = [python, str(PROJECT_ROOT / "scripts" / "06_compose.py"), "--episode", episode_id]
        timings["compose"] = run_stage("compose", cmd)

    # 汇总
    total = sum(timings.values())
    log.info(f"\n{'=' * 50}")
    log.info(f"All stages completed!")
    for name, elapsed in timings.items():
        log.info(f"  {name:12s} {elapsed:6.1f}s")
    log.info(f"  {'total':12s} {total:6.1f}s")

    ep_dir = episode_dir(episode_id)
    final_mp4 = ep_dir / f"{episode_id}_final.mp4"
    if final_mp4.exists():
        log.info(f"\nFinal output: {final_mp4}")
    else:
        log.warning(f"Final output not found: {final_mp4}")


if __name__ == "__main__":
    main()
