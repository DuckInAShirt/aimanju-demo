"""06_compose.py - MoviePy 合成最终竖屏 MP4

用法：
    python scripts/06_compose.py --episode ep01

输入：
    - episodes/ep01.yaml（剧本）
    - output/ep01/voice/shots.json（每镜时间戳，可选）
    - output/ep01/keyframes/shot_*.png（关键帧）
    - output/ep01/voice/full.wav（旁白）
    - assets/bgm.mp3（背景音乐）

输出：
    - output/ep01/ep01_final.mp4
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from moviepy.editor import (
    AudioFileClip,
    ColorClip,
    CompositeAudioClip,
    CompositeVideoClip,
    ImageClip,
    TextClip,
    concatenate_audioclips,
)

# Patch moviepy resize for Pillow >= 10 compatibility (ANTIALIAS → LANCZOS)
import moviepy.video.fx.resize as _resize_mod
if not hasattr(__import__("PIL").Image, "ANTIALIAS"):
    _orig_resizer = _resize_mod.resizer
    def _patched_resizer(pic, newsize):
        import PIL.Image as _PIL
        _PIL.ANTIALIAS = _PIL.LANCZOS
        return _orig_resizer(pic, newsize)
    _resize_mod.resizer = _patched_resizer

from PIL import Image, ImageDraw, ImageFont

from common import episode_dir, get_logger, load_episode, PROJECT_ROOT

log = get_logger("compose")

# ---------- 常量 ----------

TARGET_SIZE = (720, 1280)
FPS = 25
BITRATE = "5000k"
KEN_BURNS_PAD = 1.15  # 放大系数，防止动效露黑边
KEN_BURNS_ZOOM_MAX = 1.08
KEN_BURNS_PAN_RATIO = 0.08  # 平移最大占画面宽度的比例
CROSSFADE_DURATION = 0.3
FLASH_WHITE_DURATION = 0.12


# ---------- Ken Burns ----------


def ken_burns(
    img_path: str | Path, duration: float, camera: str, size: tuple[int, int] = TARGET_SIZE
) -> CompositeVideoClip:
    """为单张图片添加 Ken Burns 动效，返回固定画布大小的 CompositeVideoClip."""
    target_w, target_h = size

    # 1. 加载图片并适配到目标尺寸（按高度等比缩放，居中裁剪）
    clip = ImageClip(str(img_path))
    if clip.size != list(size):
        clip = clip.resize(height=target_h)
        if clip.w > target_w:
            clip = clip.crop(x_center=clip.w / 2, width=target_w, height=target_h)
        elif clip.w < target_w:
            clip = clip.resize(width=target_w)
            if clip.h > target_h:
                clip = clip.crop(y_center=clip.h / 2, width=target_w, height=target_h)

    # 2. 放大安全区，防止动效时露出黑边
    base = clip.resize(KEN_BURNS_PAD).set_duration(duration)
    base_w, base_h = base.w, base.h

    # 居中基准偏移（通常为负，表示大图超出画布的部分）
    cx = (target_w - base_w) // 2
    cy = (target_h - base_h) // 2

    max_pan = int(target_w * KEN_BURNS_PAN_RATIO)

    if camera == "zoom_in":
        moving = base.resize(lambda t: 1 + (KEN_BURNS_ZOOM_MAX - 1) * t / duration)
        moving = moving.set_position(
            lambda t: (
                (target_w - int(base_w * (1 + (KEN_BURNS_ZOOM_MAX - 1) * t / duration))) // 2,
                (target_h - int(base_h * (1 + (KEN_BURNS_ZOOM_MAX - 1) * t / duration))) // 2,
            )
        )
    elif camera == "zoom_out":
        moving = base.resize(lambda t: KEN_BURNS_ZOOM_MAX - (KEN_BURNS_ZOOM_MAX - 1) * t / duration)
        moving = moving.set_position(
            lambda t: (
                (target_w - int(base_w * (KEN_BURNS_ZOOM_MAX - (KEN_BURNS_ZOOM_MAX - 1) * t / duration))) // 2,
                (target_h - int(base_h * (KEN_BURNS_ZOOM_MAX - (KEN_BURNS_ZOOM_MAX - 1) * t / duration))) // 2,
            )
        )
    elif camera == "pan_right":
        # 画面向右移动 = 图片相对画布向左平移
        moving = base.set_position(lambda t: (cx - int(max_pan * t / duration), cy))
    elif camera == "pan_left":
        moving = base.set_position(lambda t: (cx - max_pan + int(max_pan * t / duration), cy))
    else:  # static or unknown
        moving = base.set_position(lambda t: (cx, cy))

    return CompositeVideoClip([moving], size=size).set_duration(duration)


# ---------- 转场拼接 ----------


def concatenate_with_transitions(
    clips: list, transitions: list[str], size: tuple[int, int]
) -> CompositeVideoClip:
    """按 transitions 配置拼接 clips，返回单一 CompositeVideoClip."""
    if not clips:
        return ColorClip(size=size, color=(0, 0, 0)).set_duration(0)

    if len(clips) == 1:
        return clips[0]

    layers = [clips[0]]
    offset = clips[0].duration

    for i in range(1, len(clips)):
        trans = transitions[i - 1] if i - 1 < len(transitions) else "fade"
        current = clips[i]

        if trans == "flash_white":
            white = ColorClip(size=size, color=(255, 255, 255)).set_duration(FLASH_WHITE_DURATION)
            white = white.set_start(offset)
            current = current.set_start(offset + FLASH_WHITE_DURATION)
            layers.extend([white, current])
            offset += FLASH_WHITE_DURATION + current.duration
        elif trans == "cut":
            current = current.set_start(offset)
            layers.append(current)
            offset += current.duration
        else:  # fade (default)
            current = current.set_start(offset - CROSSFADE_DURATION).crossfadein(CROSSFADE_DURATION)
            layers.append(current)
            offset += current.duration - CROSSFADE_DURATION

    return CompositeVideoClip(layers, size=size).set_duration(offset)


# ---------- 占位图（Mac 开发环境无关键帧时使用） ----------


def create_placeholder(size: tuple[int, int], shot_id: int, text: str = "") -> Path:
    """生成一张带编号和文本的占位 PNG，返回临时文件路径."""
    img = Image.new("RGB", size, color=(30, 30, 40))
    draw = ImageDraw.Draw(img)

    # 尝试加载系统字体，失败则用默认
    font_paths = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    font = None
    for fp in font_paths:
        try:
            font = ImageFont.truetype(fp, 48)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()

    lines = [f"Shot {shot_id:02d}"]
    if text:
        # 每行最多 15 个汉字，自动换行
        for i in range(0, len(text), 15):
            lines.append(text[i : i + 15])

    label = "\n".join(lines)
    bbox = draw.multiline_textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (size[0] - tw) // 2
    y = (size[1] - th) // 2
    draw.multiline_text((x, y), label, font=font, fill=(200, 200, 200))

    tmp_path = Path(tempfile.gettempdir()) / f"aimanju_placeholder_{shot_id}.png"
    img.save(tmp_path)
    return tmp_path


# ---------- 字幕 ----------


def build_subtitle_clips(
    shots: list[dict], subtitle_cfg: dict, size: tuple[int, int]
) -> list[TextClip]:
    """根据 shots 构造 TextClip 列表."""
    font_path = str(PROJECT_ROOT / subtitle_cfg.get("font", "assets/fonts/SourceHanSansCN-Heavy.otf"))
    font_size = subtitle_cfg.get("size", 68)
    color = subtitle_cfg.get("color", "#FFFFFF")
    stroke = subtitle_cfg.get("stroke", "#000000")
    stroke_width = subtitle_cfg.get("stroke_width", 5)
    pos_y = subtitle_cfg.get("position_y", 1050)

    sub_clips: list[TextClip] = []
    for shot in shots:
        start = shot.get("start_ms", 0) / 1000.0
        end = shot.get("end_ms", 0) / 1000.0
        if end <= start:
            end = start + shot.get("duration", 5.0)
        duration = end - start
        text = shot.get("text", "")
        if not text:
            continue

        try:
            sub = TextClip(
                text,
                font=font_path,
                fontsize=font_size,
                color=color,
                stroke_color=stroke,
                stroke_width=stroke_width,
                size=(size[0] - 40, None),
                method="caption",
                align="center",
            )
        except Exception as exc:
            log.warning(f"TextClip failed for shot {shot.get('id')}: {exc}")
            continue

        sub = sub.set_duration(duration).set_start(start).set_position(("center", pos_y))
        sub_clips.append(sub)

    return sub_clips


# ---------- 主流程 ----------


def compose(episode_id: str) -> Path:
    log.info(f"composing episode={episode_id}")

    # 1. 加载剧本
    ep = load_episode(episode_id)
    ep_dir = episode_dir(episode_id)
    size = tuple(ep.get("resolution", TARGET_SIZE))
    fps = ep.get("fps", FPS)

    # 2. 加载 shots（优先 shots.json，fallback yaml 估算）
    shots_json_path = ep_dir / "voice" / "shots.json"
    if shots_json_path.exists():
        shots = json.loads(shots_json_path.read_text(encoding="utf-8"))
        log.info(f"loaded {len(shots)} shots from {shots_json_path}")
    else:
        shots = ep.get("shots", [])
        # fallback：按 duration 累加估算时间戳
        offset_ms = 0
        for s in shots:
            dur_ms = int(s.get("duration", 5.0) * 1000)
            s["start_ms"] = offset_ms
            s["end_ms"] = offset_ms + dur_ms
            offset_ms += dur_ms
        log.warning(f"shots.json not found, using estimated timestamps from yaml")

    if not shots:
        raise ValueError("No shots found for episode")

    # 3. 加载关键帧并构造 Ken Burns clips
    keyframes_dir = ep_dir / "keyframes"
    video_clips = []
    for shot in shots:
        sid = shot.get("id", 0)
        img_path = keyframes_dir / f"shot_{sid:02d}.png"
        if not img_path.exists():
            log.warning(f"keyframe missing: {img_path}, using placeholder")
            img_path = create_placeholder(size, sid, shot.get("text", ""))

        camera = shot.get("camera", "static")
        duration = shot.get("duration", 5.0)
        clip = ken_burns(img_path, duration, camera, size)
        video_clips.append(clip)

    # 4. 转场配置
    trans_cfg = ep.get("transition", {})
    overrides = trans_cfg.get("overrides", {})
    default_trans = trans_cfg.get("default", "fade")
    transitions = []
    for i in range(len(video_clips) - 1):
        # overrides 的 key 是 shot id（1-based），表示该 shot 结束后的转场
        trans = overrides.get(str(i + 1), default_trans)
        transitions.append(trans)

    video = concatenate_with_transitions(video_clips, transitions, size)
    log.info(f"video track duration={video.duration:.2f}s")

    # 5. 音频：旁白
    voice_path = ep_dir / "voice" / "full.wav"
    audio_tracks = []
    if voice_path.exists():
        voice = AudioFileClip(str(voice_path))
        audio_tracks.append(voice)
        log.info(f"loaded voice: {voice.duration:.2f}s")
    else:
        log.warning(f"voice not found: {voice_path}")

    # 6. 音频：BGM
    bgm_cfg = ep.get("bgm", {})
    bgm_path = PROJECT_ROOT / bgm_cfg.get("file", "assets/bgm.mp3")
    if bgm_path.exists():
        bgm = AudioFileClip(str(bgm_path))
        target_dur = video.duration
        if bgm.duration < target_dur:
            n_loops = int(target_dur / bgm.duration) + 1
            bgm = concatenate_audioclips([bgm] * n_loops).subclip(0, target_dur)
        else:
            bgm = bgm.subclip(0, target_dur)
        bgm = bgm.volumex(bgm_cfg.get("volume", 0.18))
        audio_tracks.append(bgm)
        log.info(f"loaded bgm: {bgm.duration:.2f}s")
    else:
        log.warning(f"bgm not found: {bgm_path}")

    if audio_tracks:
        final_audio = CompositeAudioClip(audio_tracks)
        video = video.set_audio(final_audio)

    # 7. 字幕
    subtitle_cfg = ep.get("subtitle", {})
    sub_clips = build_subtitle_clips(shots, subtitle_cfg, size)
    if sub_clips:
        video = CompositeVideoClip([video] + sub_clips, size=size)
        log.info(f"added {len(sub_clips)} subtitle clips")

    # 8. 导出
    output_path = ep_dir / f"{episode_id}_final.mp4"
    log.info(f"writing video to {output_path} ...")
    video.write_videofile(
        str(output_path),
        codec="libx264",
        audio_codec="aac",
        fps=fps,
        bitrate=BITRATE,
        threads=4,
        preset="medium",
        logger=None,  # 关闭 moviepy 默认进度条，避免与 rich 日志混排
    )
    log.info(f"final video saved: {output_path}")
    return output_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", default="ep01", help="分集 id")
    args = ap.parse_args()
    compose(args.episode)


if __name__ == "__main__":
    main()
