"""05_align_subtitle.py - FunASR 反向 ASR 拿字级时间戳

用法：
    python scripts/05_align_subtitle.py --episode ep01
    python scripts/05_align_subtitle.py --episode ep01 --mock   # 按字数均分（无 FunASR 环境）

输入：
    - episodes/ep01.yaml
    - output/ep01/voice/full.wav

输出：
    - output/ep01/voice/shots.json（每镜起止时间戳）
    - output/ep01/ep01.srt（整句字幕，v1 不做逐字高亮）
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from common import episode_dir, get_logger, load_episode

log = get_logger("align_subtitle")

# ---------- 工具函数 ----------


def clean_text(text: str) -> str:
    """去除标点、空格，保留纯字符用于比对."""
    return re.sub(r"[\s\u3000\u201c\u201d\u2018\u2019,，。！？、：；;!?.]", "", text)


def ms_to_srt_time(ms: int) -> str:
    """毫秒转 SRT 时间格式 HH:MM:SS,mmm."""
    hours = ms // 3600000
    minutes = (ms % 3600000) // 60000
    seconds = (ms % 60000) // 1000
    millis = ms % 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


# ---------- Mock 对齐（无 FunASR 环境） ----------


def mock_align(shots: list[dict], total_duration: float) -> list[dict]:
    """按字数比例均分总时长."""
    total_chars = sum(len(clean_text(s.get("text", ""))) for s in shots)
    offset = 0.0
    for s in shots:
        chars = len(clean_text(s.get("text", "")))
        ratio = chars / total_chars if total_chars else 1.0 / len(shots)
        dur = total_duration * ratio
        s["start_ms"] = int(offset * 1000)
        s["end_ms"] = int((offset + dur) * 1000)
        offset += dur
    return shots


# ---------- FunASR 识别 ----------


def asr_timestamp(wav_path: Path) -> tuple[list[dict], float]:
    """
    对 wav 做 ASR，返回 (sentence_info, total_duration_ms).
    sentence_info 每项含：text, start(ms), end(ms), timestamps(list of [start_ms, end_ms])
    """
    try:
        from funasr import AutoModel
    except ImportError as exc:
        raise RuntimeError(
            "FunASR not installed. Install: pip install funasr modelscope"
        ) from exc

    log.info(f"loading FunASR models...")
    model = AutoModel(
        model="paraformer-zh",
        vad_model="fsmn-vad",
        punc_model="ct-punc",
        timestamp=True,
    )

    log.info(f"running ASR on {wav_path}")
    result = model.generate(input=str(wav_path), sentence_timestamp=True)
    
    if not result or not result[0]:
        raise RuntimeError("ASR returned empty result")

    info = result[0].get("sentence_info", [])
    total_dur = result[0].get("timestamp", [[0, 0]])[-1][-1] if result[0].get("timestamp") else 0
    
    # 标准化 sentence_info
    sentences = []
    for s in info:
        sentences.append(
            {
                "text": s.get("text", ""),
                "start": s.get("start", 0),
                "end": s.get("end", 0),
                "timestamps": s.get("timestamp", []),
            }
        )
        total_dur = max(total_dur, s.get("end", 0))

    log.info(f"ASR done: {len(sentences)} sentences, total={total_dur}ms")
    return sentences, total_dur


# ---------- 对齐算法 ----------


def align_shots(shots: list[dict], sentences: list[dict]) -> list[dict]:
    """
    将 sentence_info 的字级时间戳映射到每个 shot 上.
    策略：按字符位置线性插值.
    """
    # 1. 提取所有字级时间戳
    all_chars = []
    for s in sentences:
        text = clean_text(s["text"])
        timestamps = s.get("timestamps", [])
        # timestamps 可能是 [[start, end], ...] 或 [start, end, start, end, ...]
        # 统一处理为 list of [start, end]
        if timestamps and len(timestamps) > 0:
            if isinstance(timestamps[0], list):
                ts_list = timestamps
            else:
                # 扁平化 [s1, e1, s2, e2, ...]
                ts_list = [
                    [timestamps[i], timestamps[i + 1]]
                    for i in range(0, len(timestamps) - 1, 2)
                ]
        else:
            ts_list = []

        for i, ch in enumerate(text):
            if i < len(ts_list):
                start_ms, end_ms = ts_list[i][0], ts_list[i][1]
            else:
                # 字级时间戳缺失，用句子起止均分
                start_ms = s["start"] + int((s["end"] - s["start"]) * i / max(len(text), 1))
                end_ms = s["start"] + int((s["end"] - s["start"]) * (i + 1) / max(len(text), 1))
            all_chars.append({"char": ch, "start": start_ms, "end": end_ms})

    # 2. 计算 diff ratio
    asr_text = "".join(c["char"] for c in all_chars)
    novel_text = clean_text("".join(s.get("text", "") for s in shots))
    
    diff_ratio = abs(len(asr_text) - len(novel_text)) / max(len(novel_text), 1)
    log.info(f"align diff_ratio={diff_ratio:.2%} (asr={len(asr_text)} vs novel={len(novel_text)})")

    if diff_ratio > 0.05:
        log.warning(f"diff too large (>5%), falling back to duration-based split")
        total_dur = all_chars[-1]["end"] if all_chars else 0
        return mock_align(shots, total_dur / 1000.0)

    # 3. 按字数映射
    shot_idx = 0
    char_idx = 0
    for shot in shots:
        shot_text = clean_text(shot.get("text", ""))
        shot_len = len(shot_text)
        
        if char_idx >= len(all_chars):
            shot["start_ms"] = all_chars[-1]["end"] if all_chars else 0
            shot["end_ms"] = shot["start_ms"]
            continue

        start_char = all_chars[char_idx]
        shot["start_ms"] = start_char["start"]

        end_idx = min(char_idx + shot_len - 1, len(all_chars) - 1)
        if shot_len > 0:
            end_char = all_chars[end_idx]
            # 最后一字取 end，若有多字取最后一字 end
            if end_idx + 1 < len(all_chars):
                next_char = all_chars[end_idx + 1]
                shot["end_ms"] = next_char["start"]  # 用下一字 start 更精确
            else:
                shot["end_ms"] = end_char["end"]
        else:
            shot["end_ms"] = shot["start_ms"]

        char_idx += shot_len

    return shots


# ---------- 输出 ----------


def write_shots_json(shots: list[dict], path: Path) -> None:
    path.write_text(json.dumps(shots, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info(f"shots.json saved: {path}")


def write_srt(shots: list[dict], path: Path) -> None:
    lines = []
    for i, shot in enumerate(shots):
        start_ms = shot.get("start_ms", 0)
        end_ms = shot.get("end_ms", start_ms)
        text = shot.get("text", "").strip()
        if not text:
            continue
        lines.append(str(i + 1))
        lines.append(f"{ms_to_srt_time(start_ms)} --> {ms_to_srt_time(end_ms)}")
        lines.append(text)
        lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    log.info(f"srt saved: {path}")


# ---------- 主流程 ----------


def run_align(episode_id: str, mock: bool = False) -> tuple[Path, Path]:
    log.info(f"align subtitle episode={episode_id} mock={mock}")

    ep = load_episode(episode_id)
    shots = ep.get("shots", [])
    if not shots:
        raise ValueError("No shots found")

    out_dir = episode_dir(episode_id)
    voice_dir = out_dir / "voice"
    voice_dir.mkdir(parents=True, exist_ok=True)
    wav_path = voice_dir / "full.wav"

    if mock or not wav_path.exists():
        if not mock:
            log.warning(f"wav not found: {wav_path}, falling back to mock")
        # 估算总时长
        total_dur = sum(s.get("duration", 5.0) for s in shots)
        shots = mock_align(shots, total_dur)
    else:
        sentences, total_dur = asr_timestamp(wav_path)
        shots = align_shots(shots, sentences)

    # 写输出
    shots_json_path = voice_dir / "shots.json"
    srt_path = out_dir / f"{episode_id}.srt"
    write_shots_json(shots, shots_json_path)
    write_srt(shots, srt_path)

    return shots_json_path, srt_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", default="ep01", help="分集 id")
    ap.add_argument("--mock", action="store_true", help="按字数均分时间戳（无 FunASR 环境）")
    args = ap.parse_args()
    run_align(args.episode, mock=args.mock)


if __name__ == "__main__":
    main()
