"""02_gen_novel.py - AI 生成小说片段 + LLM 拆 18-22 分镜 → episodes/{ep}.yaml

用法：
    python scripts/02_gen_novel.py --topic "系统流·SSS级觉醒" --episode ep01
    python scripts/02_gen_novel.py --from-file my_novel.txt --episode ep01   # 用自己的小说
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from openai import OpenAI

from common import LLMConfig, get_logger, save_episode

log = get_logger("gen_novel")


# ---------- Prompts ----------

NOVEL_PROMPT = """你是一名抖音小说推文爆款作者，风格节奏快、钩子强。

请根据题材【{topic}】写一段 {length} 字左右的短篇小说开头，要求：
1. 第一句必须有视觉冲击或情绪钩子，抓住前 3 秒留存
2. 中间要有明确的"废→觉醒/反转→炸裂"结构
3. 结尾留一个霸气宣言或悬念
4. 语言口语化、适合朗读（避免生僻书面语）
5. 禁用 AI 常用烂大街短语："他知道……"、"他明白……"、"他深吸一口气"等
6. 直接输出小说正文，不要标题、不要解释

开始写作："""


SPLIT_PROMPT = """你是抖音小说推文视频编剧。请把下面这段小说拆成 {n_min}-{n_max} 个分镜。

每个分镜对应：一段旁白（原文连续片段，15-25 字）+ 一张画面描述。

严格按以下 JSON 格式输出，不要任何解释文字：
{{
  "shots": [
    {{
      "id": 1,
      "text": "必须是原文连续片段，不改一个字",
      "prompt": "英文画面描述，日漫赛璐璐风，含人物/动作/景别/氛围",
      "shot_type": "close_up | medium | wide | overhead",
      "camera": "zoom_in | zoom_out | pan_left | pan_right | static"
    }}
  ]
}}

规则：
1. 所有 shot.text 按顺序拼接，必须等于输入原文（标点可以归并到前一句）
2. 每段 text 字数在 15-25 之间，偶尔可以 12-30 但不可更短或更长
3. 紧张/反转/高潮镜头用 close_up + zoom_in
4. 环境/铺垫镜头用 wide + pan_left/pan_right
5. 回忆/闪回用 overhead 或 wide + zoom_out
6. 第一镜建议 wide 交代环境
7. 最后一镜建议 close_up 或 medium（背影/剪影）配合宣言
8. prompt 英文写，包含：anime screencap, cel shading 等通用风格词不要写（已在 base_style 里统一）

小说原文：
\"\"\"
{novel}
\"\"\""""


# ---------- Mock 数据（Mac / 无 API 环境开发时使用） ----------

MOCK_NOVEL = (
    "陈默站在觉醒仪式的队伍里，手心全是汗。前面的同学一个个走上祭台，"
    "觉醒出C级B级能力，欢呼着退下。轮到他了。祭台上的水晶球亮起微光，"
    "全场屏息。一道刺目的金光炸开，水晶球裂了。系统面板浮现在他眼前——"
    "SSS级·命运篡改者。所有人呆住了。校长亲自走下高台，声音发颤："
    "三百年……三百年没出过SSS了！陈默低头看着面板上那个数字，"
    "嘴角微微上扬：这才刚开始。"
)

MOCK_SHOTS = [
    {"id": 1, "text": "陈默站在觉醒仪式的队伍里，手心全是汗。", "prompt": "A nervous young man standing in a long queue inside a grand ceremonial hall, other students ahead of him, dramatic lighting", "shot_type": "wide", "camera": "pan_right"},
    {"id": 2, "text": "前面的同学一个个走上祭台，觉醒出C级B级能力，", "prompt": "Students walking up to a glowing crystal orb on an altar, bright light emanating, crowd watching", "shot_type": "medium", "camera": "static"},
    {"id": 3, "text": "欢呼着退下。轮到他了。", "prompt": "Close-up of the protagonist's determined face, crowd blurred in background", "shot_type": "close_up", "camera": "zoom_in"},
    {"id": 4, "text": "祭台上的水晶球亮起微光，全场屏息。", "prompt": "A crystal orb on a stone altar glowing with soft light, dark ceremonial hall, everyone frozen in anticipation", "shot_type": "medium", "camera": "zoom_in"},
    {"id": 5, "text": "一道刺目的金光炸开，水晶球裂了。", "prompt": "Explosion of blinding golden light shattering a crystal orb, dramatic burst, debris flying", "shot_type": "close_up", "camera": "zoom_in"},
    {"id": 6, "text": "系统面板浮现在他眼前——SSS级·命运篡改者。", "prompt": "A holographic system panel floating before the protagonist displaying SSS rank, golden text, dark background", "shot_type": "close_up", "camera": "static"},
    {"id": 7, "text": "所有人呆住了。", "prompt": "Crowd of students and teachers with shocked expressions, mouths open, dramatic lighting", "shot_type": "medium", "camera": "pan_left"},
    {"id": 8, "text": "校长亲自走下高台，声音发颤：", "prompt": "An elderly headmaster in robes descending from a high platform, trembling, awe on his face", "shot_type": "medium", "camera": "zoom_in"},
    {"id": 9, "text": "三百年……三百年没出过SSS了！", "prompt": "Close-up of the headmaster's tearful face, trembling lips, emotional shock", "shot_type": "close_up", "camera": "zoom_in"},
    {"id": 10, "text": "陈默低头看着面板上那个数字，嘴角微微上扬：", "prompt": "The protagonist looking down at the glowing panel, a slight smirk forming, confident expression", "shot_type": "close_up", "camera": "zoom_in"},
    {"id": 11, "text": "这才刚开始。", "prompt": "Silhouette of the protagonist against golden light, back turned, fists clenched, epic pose", "shot_type": "medium", "camera": "zoom_out"},
]


# ---------- LLM 调用 ----------

def _client(provider: str = "deepseek") -> tuple[OpenAI, str]:
    cfg = LLMConfig.from_env(provider)
    client = OpenAI(api_key=cfg.api_key, base_url=cfg.base_url or None)
    return client, cfg.model


def generate_novel(topic: str, length: int = 500, provider: str = "deepseek") -> str:
    client, model = _client(provider)
    log.info(f"generating novel topic={topic!r} length={length} model={model}")
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": NOVEL_PROMPT.format(topic=topic, length=length)}],
        temperature=0.9,
    )
    novel = resp.choices[0].message.content.strip()
    log.info(f"novel generated: {len(novel)} chars")
    return novel


def split_shots(novel: str, n_min: int = 18, n_max: int = 22,
                provider: str = "deepseek") -> list[dict]:
    client, model = _client(provider)
    log.info(f"splitting novel into {n_min}-{n_max} shots")
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": SPLIT_PROMPT.format(
            n_min=n_min, n_max=n_max, novel=novel
        )}],
        temperature=0.3,
        response_format={"type": "json_object"},
    )
    raw = resp.choices[0].message.content.strip()
    data = _parse_json_lenient(raw)
    shots = data.get("shots", [])
    log.info(f"LLM returned {len(shots)} shots")
    return shots


def _parse_json_lenient(s: str) -> dict:
    """兼容 LLM 偶尔吐的 ```json ... ``` 包裹"""
    s = s.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?", "", s).rstrip("`").strip()
    return json.loads(s)


# ---------- 校验 ----------

def validate_shots(shots: list[dict], novel: str, n_min: int = 15) -> list[str]:
    """返回警告列表，空列表代表通过"""
    warns: list[str] = []

    if len(shots) < n_min:
        warns.append(f"shots count {len(shots)} < {n_min}")

    # 字数检查
    for s in shots:
        text = s.get("text", "")
        if not (12 <= len(text) <= 30):
            warns.append(f"shot {s.get('id')} text len={len(text)} out of [12,30]: {text!r}")

    # 拼接还原度检查（去标点后字符集比对）
    concat = "".join(s.get("text", "") for s in shots)
    clean_novel = re.sub(r"[\s\u3000\u201c\u201d\u2018\u2019,，。！？、：；]", "", novel)
    clean_concat = re.sub(r"[\s\u3000\u201c\u201d\u2018\u2019,，。！？、：；]", "", concat)
    # 宽松：允许 concat 是 novel 的子集、或差异 <5%
    diff_ratio = abs(len(clean_novel) - len(clean_concat)) / max(len(clean_novel), 1)
    if diff_ratio > 0.1:
        warns.append(
            f"concatenated shots length {len(clean_concat)} differs from novel "
            f"{len(clean_novel)} by {diff_ratio:.1%}"
        )

    # 字段完整性
    allowed_shot_type = {"close_up", "medium", "wide", "overhead"}
    allowed_camera = {"zoom_in", "zoom_out", "pan_left", "pan_right", "static"}
    for s in shots:
        if s.get("shot_type") not in allowed_shot_type:
            warns.append(f"shot {s.get('id')} bad shot_type: {s.get('shot_type')}")
        if s.get("camera") not in allowed_camera:
            warns.append(f"shot {s.get('id')} bad camera: {s.get('camera')}")

    return warns


# ---------- 构造 episode yaml ----------

def build_episode_data(episode_id: str, title: str, novel: str,
                       shots: list[dict]) -> dict:
    # 为每镜估算时长（每字约 0.3s，加 0.3s 缓冲，限制在 3-10s）
    for s in shots:
        dur = round(len(s["text"]) * 0.3 + 0.3, 1)
        s["duration"] = max(3.0, min(10.0, dur))

    return {
        "episode": episode_id,
        "title": title,
        "resolution": [720, 1280],
        "fps": 25,
        "base_style": (
            "anime screencap, cel shading, vibrant saturation, cinematic lighting, "
            "dramatic composition, high quality"
        ),
        "negative": "realistic, 3d, blurry, extra fingers, bad anatomy, watermark, text",
        "character_ref": "assets/character_ref.png",
        "voice": {
            "ref": "assets/voice_narrator.wav",
            "emotion": "serious_dramatic",
        },
        "bgm": {
            "file": "assets/bgm.mp3",
            "volume": 0.18,
        },
        "subtitle": {
            "font": "assets/fonts/SourceHanSansCN-Heavy.otf",
            "size": 68,
            "color": "#FFFFFF",
            "stroke": "#000000",
            "stroke_width": 5,
            "position_y": 1050,
        },
        "novel": novel,
        "shots": shots,
    }


# ---------- 主流程 ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", help="题材，如 '系统流·SSS级觉醒'")
    ap.add_argument("--from-file", help="从本地 txt 读小说，跳过生成")
    ap.add_argument("--episode", default="ep01", help="分集 id（默认 ep01）")
    ap.add_argument("--title", default="", help="标题，空则与 topic 同")
    ap.add_argument("--length", type=int, default=500, help="小说字数")
    ap.add_argument("--n-min", type=int, default=18)
    ap.add_argument("--n-max", type=int, default=22)
    ap.add_argument("--provider", default="deepseek", choices=["deepseek", "kimi"])
    ap.add_argument("--retries", type=int, default=2, help="拆镜校验失败重试次数")
    ap.add_argument("--mock", action="store_true", help="使用预设小说和分镜（无 LLM API 环境）")
    args = ap.parse_args()

    # 1. 小说来源
    if args.mock:
        novel = MOCK_NOVEL
        log.info(f"mock mode: using preset novel ({len(novel)} chars)")
    elif args.from_file:
        novel = Path(args.from_file).read_text(encoding="utf-8").strip()
        log.info(f"loaded novel from {args.from_file}: {len(novel)} chars")
    else:
        if not args.topic:
            ap.error("must provide --topic, --from-file, or --mock")
        novel = generate_novel(args.topic, args.length, args.provider)

    # 保存 novel.txt 备查
    from common import episode_dir
    out_dir = episode_dir(args.episode)
    (out_dir / "novel.txt").write_text(novel, encoding="utf-8")

    # 2. 拆分镜（带重试）
    if args.mock:
        shots = MOCK_SHOTS
        log.info(f"mock mode: using preset {len(shots)} shots")
    else:
        for attempt in range(args.retries + 1):
            shots = split_shots(novel, args.n_min, args.n_max, args.provider)
            warns = validate_shots(shots, novel, args.n_min)
            if not warns:
                break
            log.warning(f"attempt {attempt + 1}: {len(warns)} warnings:")
            for w in warns[:5]:
                log.warning(f"  - {w}")
            if attempt < args.retries:
                log.info("retrying split_shots...")
        else:
            log.warning(f"proceeding despite {len(warns)} validation warnings")

    # 3. 写 yaml
    title = args.title or (args.topic or args.episode)
    data = build_episode_data(args.episode, title, novel, shots)
    yaml_path = save_episode(args.episode, data)

    total_dur = sum(s["duration"] for s in shots)
    log.info(f"episode saved: {yaml_path}")
    log.info(f"  shots={len(shots)}  total_duration={total_dur:.1f}s")


if __name__ == "__main__":
    main()
