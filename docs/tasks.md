# manju-mvp-demo 任务清单

> 目标：4090 本地跑通"AI 小说 → 2-3 分钟动态漫 MP4"全流程 demo
> 项目路径：`~/aimanju-demo/`

- [ ] Task 1: 环境与依赖准备
    - 1.1: 验证 NVIDIA 驱动 ≥550、CUDA 12.1+、nvidia-smi 能看到 4090
    - 1.2: 创建 miniconda 环境 `aimanju` (python 3.10)
    - 1.3: 克隆 ComfyUI + ComfyUI-Manager 并首次启动验证
    - 1.4: ComfyUI-Manager 安装 IPAdapter-Plus、ControlNet-Aux 节点包
    - 1.5: 下载权重 Illustrious-XL-v1.1 + AnimeScreencap LoRA + IPAdapter-FaceID-PlusV2 + CLIPVision-ViT-H
    - 1.6: pip 安装 IndexTTS-2 + 权重、FunASR + paraformer-zh、moviepy==1.0.3、imageio-ffmpeg、pyyaml
    - 1.7: 配置 DeepSeek/Kimi API key 到 `~/.aimanju.env`（OpenAI 兼容端点）

- [x] Task 2: 项目骨架搭建
    - 2.1: 创建 `~/aimanju-demo/` 目录结构（scripts/workflows/assets/episodes/output/tools）
    - 2.2: 写 `README.md` 说明安装和运行方式
    - 2.3: 写 `scripts/common.py`（配置加载、路径工具、日志）
    - 2.4: 写 `scripts/comfy_client.py`（submit/wait/fetch_image 封装）
    - 2.5: 写 `.gitignore`（排除 output/、checkpoints/、*.wav、*.mp4）

- [ ] Task 3: 素材准备清单（一次性手工活）
    - 3.1: 生成主角锚图 `assets/character_ref.png`：写 `tools/gen_ref.py`，用 Illustrious 出 4-8 张候选，人工挑 1 张
    - 3.2: 扒配音参考音 `assets/voice_narrator.wav`：抖音搜"小说推文"找满意男声，yt-dlp 扒视频 → ffmpeg 截 10-15s 纯人声段落去噪
    - 3.3: 下载 BGM `assets/bgm.mp3`：pixabay.com 搜 "epic cinematic" CC0 素材
    - 3.4: 下载中文字体 `assets/fonts/SourceHanSansCN-Heavy.otf`

- [x] Task 4: 小说生成与分镜拆解脚本 `scripts/02_gen_novel.py`
    - 4.1: `generate_novel(topic, length=500) -> str`：调 DeepSeek API 生成小说片段
    - 4.2: `split_shots(novel) -> list[Shot]`：DeepSeek Structured Output 按 doc §9.1 prompt 拆 18-22 分镜
    - 4.3: 校验：每段 text 15-25 字、镜数 ≥15、拼回原文一致
    - 4.4: 输出 `episodes/ep01.yaml`（含 base_style/negative/character_ref/voice/bgm/shots）

- [ ] Task 5: ComfyUI 关键帧工作流（手工搭建+导出）
    - 5.1: ComfyUI 界面搭建：Load Checkpoint(Illustrious) → LoRA(AnimeScreencap) → CLIP Text Encode → IPAdapter Unified Loader(FaceID Plus V2) → Load Image(character_ref) → IPAdapter Apply(weight=0.85) → Empty Latent(720x1280) → KSampler(30 steps, DPM++ 2M Karras) → VAE Decode → Save Image
    - 5.2: 导出 API 格式 JSON 到 `workflows/keyframe_anime.json`
    - 5.3: 人工测 1 张确认出图效果 OK

- [ ] Task 6: 批量关键帧脚本 `scripts/03_gen_keyframes.py`
    - 6.1: 加载 `ep01.yaml` 与 `keyframe_anime.json` 模板
    - 6.2: 遍历每镜注入 prompt = base_style + shot.prompt + shot_type/camera 提示词 + negative + seed
    - 6.3: comfy_client 提交并等待，下载到 `output/ep01/keyframes/shot_{id:02}.png`
    - 6.4: 失败自动重试 1 次，全部完成后打印索引表

- [ ] Task 7: TTS 脚本 `scripts/04_tts.py`
    - 7.1: 合并所有 shots.text → full_text（中间加自然停顿标点）
    - 7.2: 调 IndexTTS-2 infer，voice_ref=voice_narrator.wav, emotion=serious_dramatic，输出 `output/ep01/voice/full.wav`
    - 7.3: ffmpeg loudnorm 归一化到 -16 LUFS
    - 7.4: 显存释放（del model + torch.cuda.empty_cache）

- [ ] Task 8: 字幕时间戳脚本 `scripts/05_align_subtitle.py`
    - 8.1: FunASR paraformer-zh+VAD+punc 对 full.wav ASR，拿字级 timestamp
    - 8.2: 按 shots[i].text 累计字符位置匹配 start/end 时间
    - 8.3: 写 `output/ep01/voice/shots.json`（每镜 start_ms/end_ms）
    - 8.4: 写 `output/ep01/ep01.srt`（每镜 1 条整句字幕，v1 不做逐字高亮）
    - 8.5: 容错：识别与原文 diff >5% 时 fallback 按字数均分

- [ ] Task 9: 合成脚本 `scripts/06_compose.py`
    - 9.1: 加载 shots.json，ken_burns 函数按 camera 类型产出 20 个 ImageClip
    - 9.2: concatenate_videoclips 拼接，相邻镜 crossfadein(0.3) 默认转场
    - 9.3: 叠 full.wav 旁白（set_audio）
    - 9.4: 叠 BGM：audio_loop 填满总时长 + volumex(0.18)
    - 9.5: 烧录字幕：按 shots.json 每镜 1 个 TextClip（douyin_big：Source Han Sans Heavy 68px 白字黑边 5px，底部 1050）
    - 9.6: write_videofile → `output/ep01/ep01_final.mp4`（libx264/aac/5M/25fps）

- [ ] Task 10: 一键编排脚本 `scripts/run_all.py`
    - 10.1: argparse `--topic "系统流觉醒" --episode ep01`
    - 10.2: 顺序调 02 → 03 → 04 → 05 → 06，各阶段计时
    - 10.3: 失败时友好提示哪步失败、如何重跑

- [ ] Task 11: 首次端到端运行与调优
    - 11.1: 运行 `python scripts/run_all.py --topic "系统流·SSS级觉醒"`
    - 11.2: 按 doc §12 验收清单逐项检查 ep01_final.mp4
    - 11.3: 记录首轮问题到 `DEMO_RUN_LOG.md`
    - 11.4: 针对性调参：IPAdapter weight、TTS emotion、BGM volume，最多 2 轮重跑

- [ ] Task 12: 产出 summary.md
    - 12.1: 记录最终技术栈版本号、实测各阶段耗时、踩坑清单
    - 12.2: 列 v2 改进方向（逐字高亮、角色 LoRA、混合 Wan2.2 动态镜头、aimanju Go CLI 封装）
