# manju-mvp-demo — 4090 本地 AI 动态漫·小说推文 Demo

## 1. 目标与范围（v2 — 动态漫方向）

**一句话目标**：在 **单张 RTX 4090** 上跑通"AI 小说 → 动态漫短视频（2-3 分钟）"最小闭环，核心是**小说生成 + 配音质量 + 画面/配音节奏对齐**，不做真视频生成。

**赛道对标**：抖音「小说推文」「动态漫解说」类账号（如"桃花潭"、"绘梦工坊"底层方案）

**做什么**：
- AI 生成/用户提供一段 400-600 字小说片段
- LLM 自动拆分 15-25 个分镜（每段 15-25 字对应一张图 + 一段旁白）
- 每个分镜出一张稳定的日漫风关键帧
- IndexTTS-2 高质量旁白 + 情感标签
- MoviePy Ken Burns + 转场 + 硬字幕（按配音字级时间戳自动对齐）+ BGM

**不做（mini）**：
- 不做 AI 视频生成（LTX/Wan 全部砍掉）
- 不做对口型（整片旁白说书式，角色不开口）
- 不做角色 LoRA 训练（IPAdapter-FaceID 轻量锁定）
- 不接剪映（MoviePy 直接出片）
- 不接自动发布

## 2. Demo 产出物

- 1 个 2-3 分钟竖屏 MP4（720×1280，25fps，H.264，5 Mbps）
- 15-25 个镜头（静态图 + Ken Burns 动效）
- 单音色旁白（说书男声，带情感起伏）
- 硬字幕（字级时间戳 + 抖音说书同款大字白字黑边）
- BGM 铺底（古风/燃系，按题材）

## 3. Demo 题材（已选）：系统流·SSS 级觉醒

400 字小说片段（由 Kimi/DeepSeek 生成，用户审核微调即可）：

> 林枫蜷缩在阴冷的出租屋角落，手机屏幕上那条"今日份废物"的评论刺得他心口发痛。十八年来，他听过太多这样的嘲笑——父母早逝，家族弃子，连学校里最普通的同学都能踩他一脚。就在他握紧拳头、指甲嵌进掌心的瞬间，眼前忽然浮现出一行金光——"SSS 级觉醒系统绑定中，倒计时三秒。"三、二、一。轰！金色光柱从天穿破屋顶，林枫感到体内有某种蛰伏已久的东西在苏醒。瞳孔由黑转金，发丝无风自动。系统的机械女声冷冷响起："宿主，等级零；初始技能：神级瞬闪、一击必杀、无限复活。"林枫缓缓抬头，嘴角勾起冷笑。他看着手机上那条嘲讽的评论，轻轻一挥手——手机在半空中化作齑粉。"从今天起——"他的声音不大，却带着令天地失色的威压，"这个世界，我说了算。"

LLM 自动拆分为 18-22 镜（每 20-25 字一段），每段对应：
- **旁白文本**（直接朗读原句）
- **画面 prompt**（从句子提取名词/动作/氛围）
- **景别/运镜**（近/中/远 + 推/拉/摇）
- **时长**（按朗读语速估算 ≈ 字数 × 0.3s）

## 4. 硬件与系统基线

| 项 | 要求 |
|---|---|
| GPU | RTX 4090 24GB（16GB 也够，因为砍了视频生成） |
| OS | Ubuntu 22.04 LTS / Win11 + WSL2 |
| 驱动 | NVIDIA Driver ≥ 550，CUDA 12.1+ |
| Python | 3.10 |
| 磁盘 | ≥ 40 GB（没有视频模型权重，省一半） |
| 内存 | ≥ 32 GB |

## 5. 技术栈（大幅精简）

| 环节 | 选型 | 理由 |
|---|---|---|
| 小说生成 | **Kimi / DeepSeek 云 API** | 长文连贯性优于本地，成本 <¥0.1/集 |
| 分镜拆解 | **DeepSeek V3.2** Structured Output | 稳定输出 JSON，本地 Qwen3-VL 也可替换 |
| 关键帧 | **ComfyUI + Illustrious XL v1.1** + AnimeScreencap LoRA + IPAdapter-FaceID | 日漫 SOTA，锁主角 |
| **TTS（核心）** | **IndexTTS-2** | 零样本克隆 + 情感标签 + 时长控制，漫剧声优级 |
| 字级时间戳 | **FunASR Paraformer**（对生成的 wav 反向识别） | 拿到每个字的精确时间戳 |
| BGM | Pixabay CC0 手下 | - |
| 合成 | **MoviePy 1.0.3 + FFmpeg 6**（Ken Burns + 转场 + 字幕烧录） | 纯代码 |

**显存峰值**：仅 ComfyUI + IndexTTS-2 分时运行，16GB 卡也能跑。

## 6. 项目目录

建议路径：`~/aimanju-demo/`

```
aimanju-demo/
├── README.md
├── scripts/
│   ├── 01_setup.sh               # 装 ComfyUI + IndexTTS-2 + FunASR + MoviePy
│   ├── 02_gen_novel.py           # 调 Kimi/DeepSeek 生成小说 + 拆分镜 → ep01.yaml
│   ├── 03_gen_keyframes.py       # ComfyUI 批量出图
│   ├── 04_tts.py                 # IndexTTS-2 生成旁白 + 按分镜拼接
│   ├── 05_align_subtitle.py      # FunASR 出字级时间戳 SRT
│   ├── 06_compose.py             # MoviePy 合成最终 MP4
│   └── comfy_client.py
├── workflows/
│   └── keyframe_anime.json
├── assets/
│   ├── character_ref.png         # 主角锚图
│   ├── voice_narrator.wav        # 旁白参考音 ≥10s
│   └── bgm.mp3
├── episodes/
│   └── ep01.yaml                 # 02 脚本生成 / 用户手写也可
└── output/ep01/
    ├── novel.txt
    ├── keyframes/shot_01..NN.png
    ├── voice/full.wav            # 整段旁白（一次生成效果更连贯）
    ├── voice/shots.json          # 每镜的起止时间戳
    ├── ep01.srt                  # 字级字幕
    └── ep01_final.mp4
```

## 7. ep01.yaml 示例（LLM 输出结构）

```yaml
episode: ep01
title: "SSS级觉醒·从废物到神"
resolution: [720, 1280]
fps: 25
base_style: "anime screencap, cel shading, vibrant saturation, cinematic lighting, dramatic"
negative: "realistic, 3d, blurry, extra fingers, bad anatomy"

character_ref: assets/character_ref.png
voice: {ref: assets/voice_narrator.wav, emotion: "serious_dramatic"}

bgm: {file: assets/bgm.mp3, volume: 0.18}

# 由 scripts/02_gen_novel.py 自动产出
shots:
  - id: 1
    text: "林枫蜷缩在阴冷的出租屋角落，"
    prompt: "少年蜷缩在阴暗的出租屋角落，昏黄灯光，压抑氛围，俯视中景"
    shot_type: medium_overhead
    camera: "zoom_in_slow"       # Ken Burns: 缓慢推近

  - id: 2
    text: "手机屏幕上那条"今日份废物"的评论刺得他心口发痛。"
    prompt: "手机屏幕特写，社交评论界面，屏幕蓝光映在少年脸上"
    shot_type: close_up
    camera: "pan_right"

  - id: 3
    text: "十八年来，他听过太多这样的嘲笑——"
    prompt: "回忆画面，几个同龄人嘲笑指着少年，色调冷蓝"
    shot_type: medium
    camera: "zoom_out"

  # ...共 18-22 镜，由 LLM 拆分生成

transition:
  default: fade        # 默认淡入淡出
  overrides:
    3: flash_white     # 切回忆用白闪
    10: zoom_in_cut    # 觉醒高潮用推镜硬切

subtitle:
  style: "douyin_big"  # 抖音说书同款：大字、粗体、白字黑边
  font: "Source Han Sans Heavy"
  size: 68
  color: "#FFFFFF"
  stroke: "#000000"
  stroke_width: 5
  position: [center, 1050]
  word_by_word: true   # 按字级时间戳逐字高亮（可选）
```

## 8. 数据流

```
（可选）Kimi/DeepSeek 生成 400 字小说
         │
         ▼
DeepSeek Structured Output 拆 18-22 分镜 → ep01.yaml
         │
         ├─(03)─► ComfyUI (Illustrious + IPAdapter)
         │        批量出 18-22 张 720×1280 关键帧
         │
         ├─(04)─► IndexTTS-2 一次性生成整段旁白 full.wav
         │        （整段生成比分段拼接情感更连贯）
         │        + 按原文断句反推每镜时间戳 shots.json
         │
         ├─(05)─► FunASR 对 full.wav 反向识别
         │        → 字级时间戳 SRT（抖音逐字高亮同款）
         │
         └─(06)─► MoviePy 合成
                  · 按 shots.json 每镜时间切 keyframe
                  · 为每张图加 Ken Burns（推/拉/摇，持续整个镜头时长）
                  · 镜头间加 transition（默认 fade，高潮节点 flash/cut）
                  · 叠 full.wav 旁白（整段，无裁剪）
                  · 烧录 SRT 字幕（逐字高亮效果）
                  · 混入 BGM（-14 LUFS 归一化，旁白闪避 ducking -6dB）
                  · 导出 ep01_final.mp4
```

## 9. 关键实现细节

### 9.1 LLM 拆分镜 Prompt（核心）

```
你是抖音小说推文编剧。请把下面这段小说拆成 18-22 个分镜，每个分镜对应一段旁白（15-25 字）+ 一张画面描述。

输出严格 JSON 格式：
{
  "shots": [
    {
      "id": 1,
      "text": "原文的这一段（不改字）",
      "prompt": "英文画面描述，日漫赛璐璐风，含人物/动作/景别/氛围",
      "shot_type": "close_up/medium/wide/overhead",
      "camera": "zoom_in/zoom_out/pan_left/pan_right/static"
    }
  ]
}

规则：
1. text 字段必须是原文连续片段，不能改动字词（TTS 需要原文）
2. 紧张/反转节点用 close_up + zoom_in
3. 环境/铺垫用 wide + pan
4. 回忆段用 overhead 或 wide + zoom_out
5. 第一镜必须是 wide 交代环境，最后一镜必须是 close_up 或宣言画面

小说原文：
{novel}
```

### 9.2 整段 TTS 的时间戳反推

IndexTTS-2 一次性生成完整 `full.wav` 比分段生成更自然（避免镜头间气口断裂）。获取每镜起止时间戳的方法：

```python
# 方案：用 FunASR 对 full.wav 做 ASR，拿到每个字的时间戳
# 然后按原文句子对齐，每句首字时间 = 该镜头起始时间
from funasr import AutoModel
asr = AutoModel(model="paraformer-zh", vad_model="fsmn-vad",
                punc_model="ct-punc", timestamp=True)
result = asr.generate(input="output/ep01/voice/full.wav",
                      sentence_timestamp=True)
# result[0]["sentence_info"] = [{text, start, end, timestamp(字级)}, ...]
# 按 shots[i].text 长度累加字数，去 sentence_info 里找对应区间
```

### 9.3 Ken Burns 效果（MoviePy）

```python
def ken_burns(img_path, duration, camera="zoom_in"):
    clip = ImageClip(img_path).set_duration(duration)
    w, h = clip.size
    if camera == "zoom_in":
        return clip.resize(lambda t: 1 + 0.08 * t / duration)  # 每秒放大 8%
    if camera == "zoom_out":
        return clip.resize(lambda t: 1.1 - 0.08 * t / duration)
    if camera == "pan_right":
        return clip.set_position(lambda t: (-int(60 * t / duration), 0))
    # ... pan_left / static
```

### 9.4 转场

```python
# fade（默认）
clips_with_xfade = [c.crossfadein(0.3) if i > 0 else c for i, c in enumerate(clips)]
# flash_white（高潮节点）
flash = ColorClip((720, 1280), color=(255,255,255), duration=0.12)
# zoom_in_cut 直接拼，不加转场
```

### 9.5 抖音大字字幕（逐字高亮）

参考 `douyin_big` 风格：黑边白字 + 当前正在念的字放大 1.15×、高亮黄色。MoviePy 实现：把每个字做成独立 TextClip，按时间戳 set_start，并用 resize 做脉冲动效。

如果嫌麻烦，**v1 先只做整句字幕**，逐字高亮放 v2。

## 10. 预期性能（4090 实测参考）

| 阶段 | 耗时 |
|---|---|
| LLM 小说 + 拆分镜（云 API） | ~30s |
| ComfyUI 关键帧 ×20 张 | ~2 min |
| IndexTTS-2 整段 180s 旁白 | ~40s |
| FunASR 时间戳 | ~10s |
| MoviePy 合成 + 烧录字幕 + BGM | ~1.5 min |
| **端到端** | **≈ 5 分钟/集** |

比视频生成版快 **3 倍以上**，且质量对动态漫赛道完全够用。

## 11. 异常与边界

| 场景 | 处理 |
|---|---|
| LLM 拆分镜不均匀 | 限制 `len(text) in [15, 25]`，超范围重试 |
| IndexTTS-2 某句情感不对 | 在 YAML 该镜加 `emotion: angry/sad/dramatic` 覆盖 |
| 关键帧主角崩脸 | 提高 IPAdapter weight；或切到远景/背景构图 prompt |
| FunASR 时间戳与原文对不齐（多/少字） | 用 diff 算法模糊匹配，失败则均分时间 |
| Ken Burns 推镜超出边界黑边 | 关键帧首尾留 10% padding，resize 时裁中心 |
| BGM 盖过旁白 | ffmpeg `sidechaincompress` 做 ducking |

## 12. 验收标准

- [ ] `python scripts/run_all.py --topic "系统流觉醒"` 单命令跑通
- [ ] 产出 `ep01_final.mp4` 可 QuickTime/VLC 播放
- [ ] 时长 120-180s，镜头数 15-25
- [ ] 主角出现的镜头（至少 10 个）形象基本一致
- [ ] 字幕按字级时间戳对齐，无错字
- [ ] 旁白情感起伏自然（铺垫平稳、觉醒高涨、宣言冷峻）
- [ ] 端到端耗时 ≤ 8 分钟

## 13. 后续演进（v2/v3）

- **v2**：逐字高亮字幕、角色对白镜头（部分画面叠气泡对白、不做 lip-sync）
- **v3**：角色 LoRA 替代 IPAdapter，提升 20+ 镜头一致性
- **v4**：加回部分关键动态镜头（打斗/觉醒用 Wan2.2-I2V，日常镜头保持静态图）— 混合动态漫 + 真动画
- **v5**：多集连载（角色资产复用、LLM 写长篇分集大纲）
- **v6**：封装为 `aimanju` Go CLI，复用 gocommit cobra 结构
- **v7**：接剪映草稿协议 / 自动发布 API
