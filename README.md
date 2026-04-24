# aimanju-demo

> AI 动态漫·小说推文生产线 · MVP Demo
> 目标：单张 RTX 4090 本地跑通"AI 小说 → 2-3 分钟竖屏视频"全流程

---

## 项目定位

本项目是一条**面向抖音/视频号「小说推文 / 动态漫解说」赛道**的本地化 AI 生产线。

**为什么做**：
- 赛道验证过，头部账号月入 2-5 万，新手账号月入 1-3 万可达
- 云端工具链单集成本 ¥30-350，60 集可省 ¥2k-21k
- 4090 全本地化后单集成本 ≈ 电费 ¥1-2
- 顺便锻炼多模态 AI 工程能力，可沉淀为开源工具

**为什么不做 AI 视频生成**：
- 抖音同类账号 90% 都是静态图 + Ken Burns（推拉摇移）+ 转场，不是真视频
- 砍掉视频生成后单集耗时从 16 min 降到 5 min，主角一致性压力骤降
- v4+ 再按需加回关键动态镜头（觉醒/打斗用 Wan2.2，日常保持静态）

---

## 整体方案（一图流）

```
 ┌──────────────────────────────────────────────────────────────┐
 │ 输入：题材关键词（例："系统流·SSS级觉醒"）                    │
 └──────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┼────────────────┐
              ▼               ▼                ▼
      ① 小说生成        ② 分镜拆解         ep01.yaml
      DeepSeek API     DeepSeek JSON       (18-22 shots)
              │
              ▼
      ③ 批量关键帧
      ComfyUI + Illustrious XL + IPAdapter-FaceID
      → output/ep01/keyframes/shot_01..NN.png
              │
              ▼
      ④ 旁白配音（整段一次性生成）
      IndexTTS-2（零样本克隆参考音色）
      → output/ep01/voice/full.wav
              │
              ▼
      ⑤ 字级时间戳对齐
      FunASR Paraformer（反向 ASR 拿每字时间戳）
      → output/ep01/voice/shots.json + ep01.srt
              │
              ▼
      ⑥ 合成
      MoviePy: Ken Burns 动效 + 转场 + 字幕烧录 + BGM
      → output/ep01/ep01_final.mp4  ← 最终产物
```

**核心设计取舍**：
- 配音优先，画面次之 —— 小说推文赛道胜负手是旁白的声优感
- 整段生成一次性 TTS，不分段拼接，避免气口断裂
- 逐字高亮字幕放 v2，v1 先做整句

---

## 技术栈

| 环节 | 选型 | License | 作用 |
|---|---|---|---|
| 小说生成 | DeepSeek / Kimi 云 API | 商用 | 长文连贯性最佳 |
| 分镜拆解 | DeepSeek Structured Output | - | JSON 稳定输出 |
| 关键帧 | ComfyUI + Illustrious XL v1.1 | Apache/自由 | 日漫 SOTA |
| 角色锚定 | IPAdapter-FaceID-PlusV2 | MIT | 轻量角色一致性 |
| 风格 LoRA | AnimeScreencap v2 | Civitai 自由 | 赛璐璐动漫味 |
| TTS | IndexTTS-2（B 站） | Apache-2.0 | 零样本克隆 + 情感 |
| ASR/字幕 | FunASR Paraformer-zh | Apache-2.0 | 中文字级时间戳 |
| 合成 | MoviePy 1.0.3 + FFmpeg 6 | MIT | Ken Burns + 字幕 |

**全部商用友好 License**。

---

## 硬件要求

| 项 | 要求 |
|---|---|
| GPU | RTX 4090 24GB（3090/4080 16GB 也够，因为无视频生成） |
| OS | Ubuntu 22.04 LTS 首选 / Windows 11 + WSL2 Ubuntu |
| 驱动 | NVIDIA Driver ≥ 550，CUDA 12.1+ |
| Python | 3.10（ComfyUI 最稳） |
| 磁盘 | ≥ 40 GB（权重约 25 GB + 输出） |
| 内存 | ≥ 32 GB |

**Mac 用户注意**：Mac 不支持 CUDA，开发时可以写代码，但运行必须在 Linux/Windows 4090 机器上。

---

## 目录结构

```
aimanju-demo/
├── README.md                     ← 你现在看的
├── docs/
│   ├── doc.md                    # 详细设计文档
│   └── tasks.md                  # 任务清单（12 个顶层任务）
├── scripts/
│   ├── common.py                 # 配置 / 路径 / 日志
│   ├── comfy_client.py           # ComfyUI API 客户端封装
│   ├── 02_gen_novel.py           # 小说生成 + 分镜拆解
│   ├── 03_gen_keyframes.py       # ComfyUI 批量关键帧
│   ├── 04_tts.py                 # IndexTTS-2 整段配音
│   ├── 05_align_subtitle.py      # FunASR 字级时间戳 + SRT
│   ├── 06_compose.py             # MoviePy 合成最终视频
│   └── run_all.py                # 一键编排
├── workflows/
│   └── keyframe_anime.json       # ComfyUI 工作流（API 格式）
├── tools/
│   └── gen_ref.py                # 生成主角锚图候选
├── assets/
│   ├── character_ref.png         # 主角锚图（首次运行生成）
│   ├── voice_narrator.wav        # 旁白参考音 ≥10s
│   ├── bgm.mp3                   # 背景音乐 CC0
│   ├── fonts/
│   │   └── SourceHanSansCN-Heavy.otf
│   └── sfx/                      # v2 用
├── episodes/
│   └── ep01.yaml                 # 分集剧本（02 脚本自动生成）
└── output/
    └── ep01/                     # 每集一个目录
        ├── novel.txt
        ├── keyframes/
        ├── voice/
        ├── ep01.srt
        └── ep01_final.mp4        ← 最终产物
```

---

## 快速开始

### 1. 克隆仓库

```bash
git clone <repo-url> aimanju-demo && cd aimanju-demo
```

### 2. 装依赖

```bash
# Python 环境
conda create -n aimanju python=3.10 -y
conda activate aimanju

# Python 包
pip install -r requirements.txt   # TODO Task 2 产出

# ComfyUI（另装独立实例）
git clone https://github.com/comfyanonymous/ComfyUI ~/ComfyUI
cd ~/ComfyUI && pip install -r requirements.txt
# 装 ComfyUI-Manager、IPAdapter-Plus、ControlNet-Aux 节点包（见 docs/setup.md）

# 下载权重（约 25 GB，清单在 docs/weights.md）
bash scripts/01_setup.sh           # TODO Task 1 产出
```

### 3. 配置 API Key

```bash
cp .env.example ~/.aimanju.env
# 编辑填入 DeepSeek 或 Kimi 的 API key
```

### 4. 准备素材（一次性）

- `assets/character_ref.png`: 运行 `python tools/gen_ref.py` 生成候选，人工挑选
- `assets/voice_narrator.wav`: 抖音搜"小说推文"扒 10-15s 满意男声
- `assets/bgm.mp3`: pixabay.com 搜 "epic cinematic" CC0 下载

### 5. 启动 ComfyUI（后台）

```bash
cd ~/ComfyUI && python main.py --listen 127.0.0.1 --port 8188
```

### 6. 一键生成

```bash
python scripts/run_all.py --topic "系统流·SSS级觉醒" --episode ep01
# 端到端 ≈ 5 分钟
# 产物：output/ep01/ep01_final.mp4
```

---

## 项目状态（2026-04）

**当前进度**：脚本开发完成 · Task 9/12（Mac 可写代码全部落地，待 4090 实机联调）

| Task | 状态 | 负责人 |
|---|---|---|
| 1. 环境与依赖 | ⬜ | - |
| 2. 项目骨架 | ✅ | - |
| 3. 素材准备 | ⬜ | - |
| 4. 小说+分镜脚本 | ✅ | - |
| 5. ComfyUI 工作流 | ⬜ | - |
| 6. 关键帧脚本 | ✅ | - |
| 7. TTS 脚本 | ✅ | - |
| 8. 字幕对齐 | ✅ | - |
| 9. 合成脚本 | ✅ | - |
| 10. 一键编排 | ✅ | - |
| 11. 首次运行调优 | ⬜ | - |
| 12. summary 产出 | ⬜ | - |

详细任务描述见 [docs/tasks.md](docs/tasks.md)。

---

## 协作说明（给同学）

### 如何参与

1. **读文档**：先通读本 README + `docs/doc.md`（完整设计）+ `docs/tasks.md`（任务清单）+ `docs/roadmap.md`（长期路线图/Skill 族架构）
2. **选任务**：在 `docs/tasks.md` 里认领一个 Task，在上面的表格里写上你的名字
3. **跑 demo**：建议先跑通一遍端到端 demo 再动手改
4. **分支开发**：`feat/task-X-description` 分支，PR 前自测可跑通

### 分工建议

| 你擅长 | 推荐任务 |
|---|---|
| Python + API 联调 | Task 4（小说+分镜 LLM Prompt 工程） |
| ComfyUI / SD 生态 | Task 5 + 6（工作流 + 批量出图） |
| 音频处理 | Task 7 + 8（TTS + 字级时间戳） |
| 视频剪辑 / FFmpeg | Task 9（Ken Burns + 转场 + 字幕烧录） |
| DevOps / CLI | Task 10（一键编排）+ 后续 Go CLI 封装 |

### 讨论议题（建议先拍板）

- [ ] **确认 4090 机器归属**：谁的机器、远程还是本地运行
- [ ] **题材列表**：除系统流外再选 2-3 个题材模板（校园重生 / 都市逆袭 / 古风虐恋），好复用脚本
- [ ] **账号运营分工**：谁审剧本、谁剪最终版、谁发布、谁运营评论区
- [ ] **变现路径**：优先做流量分成（中视频计划）还是小程序分销（九州/容量/点众）
- [ ] **节奏**：每周产出几集？单集质量 vs 日更数量如何取舍？
- [ ] **代码开源策略**：跑通后要不要开源到 GitHub（个人 IP + 可能引流同行）

### 协作原则

- **砍功能比加功能重要**：doc.md 已经砍了视频生成、对口型、LoRA 训练、自动发布，v1 先跑通再说，不要提前优化
- **素材审美 AI 替代不了**：主角锚图、配音参考音、BGM 选型，必须人工拍板，别浪费算力瞎试
- **踩坑写进 `DEMO_RUN_LOG.md`**：首次运行一定出问题，把问题+解法记下来，避免重复踩

---

## 相关调研

完整调研文档在 `/Users/xinranzhao/papers/research_ai-manju-video/`（未入库，私人研究）：

- `research_report.md` — 市场/变现/工具链综合报告
- `research_report_local.md` — 4090 本地化方案详细报告
- `findings_market.md` — 市场与变现信源（20 条）
- `findings_toolchain.md` — 工具链横评（11 款视频模型 + TTS + 图像）
- `findings_legal_path.md` — 合规与 SOP（AIGC 标识新规）
- `findings_local_video.md` — 本地视频模型（Wan/LTX/SkyReels）
- `findings_local_mllm_img.md` — 本地多模态与图像生成
- `findings_local_tts_pipeline.md` — 本地 TTS 与编排工具链

想深入任何一块可以直接读对应 findings 文件。

---

## 合规 Checklist（发布前必过）

- [ ] 视频起始 2 秒内叠加"本内容由 AI 生成"文字标识（2025-09 强标）
- [ ] 剪映/FFmpeg 导出时保留 C2PA 隐式水印元数据
- [ ] **禁止** AI 换脸真人明星、政治人物、已去世人物
- [ ] 小说原创，不抄袭番茄/起点/晋江原文（有全文扫描维权）
- [ ] 同人题材不使用原 IP 角色名 + Logo，改"气质/设定同款"
- [ ] 保留 prompt + 生成日志，应对投诉举证

详见 `/Users/xinranzhao/papers/research_ai-manju-video/findings_legal_path.md`。

---

## Roadmap

- **v1（当前）**：系统流单集 demo 跑通，纯静态图 + Ken Burns + 整句字幕
- **v2**：逐字高亮字幕 + 多题材模板（校园/都市/古风） + 角色对白气泡
- **v3**：角色 LoRA 训练替代 IPAdapter，跨集角色复用
- **v4**：混合动态（觉醒/打斗镜头用 Wan2.2-I2V，日常保持静态）
- **v5**：剪映草稿协议接入 + 简单自动发布 API
- **v6**：封装为 `aimanju` Go CLI（复用姊妹项目 gocommit 的 cobra 结构）
- **v7**：多账号矩阵运营工具 + 数据看板

---

## License

TBD（待讨论：MIT / Apache-2.0 / AGPL，取决于是否开源）

---

## 联系

- 项目发起人：@xinranzhao (DuckInAShert)
- 协作者：_待补充_
