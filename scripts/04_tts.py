"""04_tts.py - IndexTTS-2 整段旁白生成

用法：
    python scripts/04_tts.py --episode ep01

输入：
    - episodes/ep01.yaml（剧本，提取 shots[].text 合并）
    - assets/voice_narrator.wav（参考音色）

输出：
    - output/ep01/voice/full.wav
"""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from common import episode_dir, get_logger, load_episode, PROJECT_ROOT

log = get_logger("tts")

# ---------- Mock TTS（Mac / 无 GPU 环境开发时使用） ----------


def mock_tts(text: str, output_path: Path, sample_rate: int = 24000) -> Path:
    """生成一段静音/占位 WAV，长度按字数估算（≈ 0.25 s/字）."""
    duration = max(3.0, len(text) * 0.25)
    samples = np.zeros(int(duration * sample_rate), dtype=np.float32)
    sf.write(str(output_path), samples, sample_rate)
    log.info(f"mock TTS generated: {output_path} ({duration:.1f}s)")
    return output_path


# ---------- IndexTTS-2 适配器 ----------


def _try_import_index_tts():
    """尝试多种方式导入 IndexTTS，返回类或 None."""
    try:
        from indextts.infer import IndexTTS

        return IndexTTS
    except Exception:
        pass
    try:
        from indextts import IndexTTS

        return IndexTTS
    except Exception:
        pass
    return None


def tts_infer(
    text: str,
    ref_wav: Path,
    output_path: Path,
    emotion: str = "serious_dramatic",
    model_dir: str | None = None,
) -> Path:
    """调用 IndexTTS-2 生成整段旁白."""
    IndexTTS = _try_import_index_tts()
    if IndexTTS is None:
        raise RuntimeError(
            "IndexTTS not installed. Install: "
            "pip install git+https://github.com/index-tts/index-tts"
        )

    if model_dir is None:
        model_dir = os.getenv("INDEXTTS_MODEL_DIR", str(Path.home() / "index-tts"))
    cfg_path = os.path.join(model_dir, "config.yaml")

    log.info(f"loading IndexTTS from {model_dir}")
    tts = IndexTTS(model_dir=model_dir, cfg_path=cfg_path)

    # 情感标签映射（IndexTTS-2 可能支持 emotion 参数，若不支持则忽略）
    try:
        tts.infer(
            audio_prompt=str(ref_wav),
            text=text,
            output_path=str(output_path),
            emotion=emotion,
        )
    except TypeError:
        # emotion 参数不支持，回退
        tts.infer(audio_prompt=str(ref_wav), text=text, output_path=str(output_path))

    log.info(f"TTS generated: {output_path}")
    return output_path


# ---------- 后处理 ----------


def loudnorm(wav_path: Path, target_lufs: float = -16.0) -> Path:
    """ffmpeg loudnorm 归一化，覆盖原文件."""
    tmp_path = wav_path.with_suffix(".tmp.wav")
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(wav_path),
        "-af",
        f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11",
        "-ar",
        "24000",
        "-ac",
        "1",
        str(tmp_path),
    ]
    log.info(f"running loudnorm on {wav_path}")
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    tmp_path.replace(wav_path)
    log.info(f"loudnorm done: {wav_path}")
    return wav_path


# ---------- 主流程 ----------


def merge_text(shots: list[dict]) -> str:
    """合并所有 shots.text，镜间插入自然停顿."""
    parts = []
    for i, shot in enumerate(shots):
        text = shot.get("text", "").strip()
        if not text:
            continue
        parts.append(text)
        # 镜间插入停顿：若当前文本末尾已有标点则不加，否则加逗号
        if i < len(shots) - 1:
            if text and text[-1] not in "，。！？、：；,\.!?":
                parts.append("，")
    return "".join(parts)


def run_tts(episode_id: str, mock: bool = False) -> Path:
    log.info(f"TTS episode={episode_id} mock={mock}")

    ep = load_episode(episode_id)
    shots = ep.get("shots", [])
    if not shots:
        raise ValueError("No shots found")

    # 合并文本
    full_text = merge_text(shots)
    log.info(f"merged text: {len(full_text)} chars")

    # 准备输出目录
    out_dir = episode_dir(episode_id)
    voice_dir = out_dir / "voice"
    voice_dir.mkdir(parents=True, exist_ok=True)
    output_path = voice_dir / "full.wav"

    # 参考音色
    voice_cfg = ep.get("voice", {})
    ref_wav = PROJECT_ROOT / voice_cfg.get("ref", "assets/voice_narrator.wav")
    if not ref_wav.exists() and not mock:
        log.warning(f"ref wav not found: {ref_wav}, falling back to mock")
        mock = True

    emotion = voice_cfg.get("emotion", "serious_dramatic")

    if mock:
        mock_tts(full_text, output_path)
    else:
        tts_infer(full_text, ref_wav, output_path, emotion=emotion)
        loudnorm(output_path)

        # 显存释放
        try:
            import torch

            torch.cuda.empty_cache()
            log.info("CUDA cache cleared")
        except Exception:
            pass

    return output_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", default="ep01", help="分集 id")
    ap.add_argument("--mock", action="store_true", help="生成静音占位 WAV（无 IndexTTS 环境）")
    args = ap.parse_args()
    run_tts(args.episode, mock=args.mock)


if __name__ == "__main__":
    main()
