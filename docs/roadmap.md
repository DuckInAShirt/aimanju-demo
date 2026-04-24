# aimanju Roadmap — AI 原生 Skill 族 三阶段计划

> 本文档是 aimanju-demo 项目的长期路线图，定义从 MVP 到 Agent 全托管的演进路径。
> 任务级清单见 [tasks.md](tasks.md)，详细技术设计见 [doc.md](doc.md)。

## 终极目标

**Comate Agent 接管完整生产流程**：用户给主题 → Agent 对齐需求 → Agent 自动调度 Skill 族完成"小说 → 视频 → 发布 → 监控"全链路。

## 架构决策

- **Skill 族**（多个单一职责 Skill，Agent 组合调用）
- **MVP 允许中等人工节点**：手工搭 ComfyUI 工作流 + 挑锚图 + 下 BGM + 扒配音参考

---

## Skill 族设计

每个环节 = 一个独立 Skill，Agent 可单独或组合调用。

| Skill | 输入 | 输出 | 引入阶段 |
|---|---|---|---|
| `aimanju-novel` | 题材/长度/风格 | 小说文本 + 分镜 yaml | 阶段二 |
| `aimanju-character` | 角色描述 | 锚图 png（AI 出候选 + 自动打分选优） | 阶段二 |
| `aimanju-keyframes` | ep.yaml + 锚图 | 关键帧 png × N | 阶段二 |
| `aimanju-tts` | 小说文本 + 音色 | full.wav | 阶段二 |
| `aimanju-subtitle` | full.wav + 原文 | shots.json + srt | 阶段二 |
| `aimanju-compose` | 素材全集 | final.mp4（含 AI 标识水印） | 阶段二 |
| `aimanju-qc` | final.mp4 + 源数据 | 质量报告 json | 阶段二 |
| `aimanju-publish` | final.mp4 + 平台策略 | 发布链接 | 阶段三 |
| `aimanju-dashboard` | 已发布视频 | 数据看板 | 阶段三 |

---

## 阶段一：MVP 跑通（允许人工）

**目标**：4090 上出第一集完整视频。每个环节先裸脚本，不做 Skill 封装。

### 保留的人工节点（中等）

1. 4090 上手工搭 ComfyUI 工作流（Task 5，导出 JSON）
2. 人工挑选角色锚图（`tools/gen_ref.py` 出 4-8 张候选 → 选 1）
3. 人工下 BGM（pixabay 搜 CC0）
4. 人工扒配音参考音（抖音 yt-dlp + ffmpeg 截 10-15s）

### 阶段一必做清单

1. **Mac 链路验证**：`run_all.py --mock --skip-keyframes` 跑通 02→04→05→06，验证无 bug
2. **`tools/gen_ref.py`**：角色锚图候选生成脚本（ComfyUI API 出 8 张 720×1280）
3. **合规烧录**：`06_compose.py` 补 "AI 生成" 水印（前 2 秒叠加文字），C2PA 元数据保留
4. **`scripts/07_qc.py`**：基础质量检查（关键帧数量对齐、音频时长、字幕行数、MP4 可播放），跑完自动出报告
5. **生成配方 `recipe.yaml`**：每集 output 目录保存完整参数（prompt/seed/模型版本/LoRA），可复现
6. **`docs/setup_4090.md`**：4090 环境准备清单（驱动/ComfyUI/权重下载/首次启动验证）
7. **Task 1/3/5/11**：4090 上的环境、素材、工作流、端到端联调
8. **Task 12**：产出 summary.md

---

## 阶段二：Skill 族封装 + 质量迭代

**目标**：每个环节封装成 Comate Skill，符合 Skill 规范，可被 Agent 单独调用；同时质量可达抖音小说推文赛道中上水平。

### 2.1 Skill 族封装

- 每个 Skill 一个独立目录（`skills/aimanju-novel/`、`skills/aimanju-keyframes/` 等）
- 遵循 Comate Skill 规范：`SKILL.md`（描述/触发词/流程）+ 实现脚本
- 明确的 input schema / output schema
- Agent 可组合调用（如"只重配音不重画面"）

### 2.2 消除部分人工节点

- **锚图**：`aimanju-character` 加 CLIP 打分自动选优，人工可跳过
- **BGM**：按情绪标签从本地素材库自动匹配（先不接 Suno）
- **配音参考**：按题材自动匹配内置音色库

### 2.3 质量迭代

- 逐字高亮字幕
- 多题材模板（系统流/校园重生/都市逆袭/古风虐恋）
- 快节奏剪辑模式（`--pace fast`）
- 关键帧并行生成
- ComfyUI/TTS 分进程分时降低显存峰值

---

## 阶段三：Agent 全托管

**目标**：用户给主题 + 几轮需求对齐 → Agent 自动完成"生成→发布→监控"。

### 3.1 需求对齐模板

Agent 固定的 4-6 个澄清问题：
- 题材/细分类型
- 主角性别/性格
- 音色偏好
- 时长/镜头数
- 目标平台
- 发布时间

### 3.2 发布自动化（`aimanju-publish`）

- B 站：官方 API
- 抖音/视频号：RPA（Playwright 模拟）
- 标题/标签/封面文案：LLM 自动生成

### 3.3 数据监控（`aimanju-dashboard`）

- 播放量/点赞/评论/完播率抓取
- A/B 测试：同题材多版本对比
- 反馈迭代：数据好的模板自动复用

### 3.4 Agent 编排 Skill

Agent 拿到需求后的调度逻辑：

```
aimanju-novel → 人工审阅（可选）→ aimanju-character → aimanju-keyframes
→ aimanju-tts → aimanju-subtitle → aimanju-compose → aimanju-qc
→（qc 通过）aimanju-publish → aimanju-dashboard
```

---

## 当前立即要做的 3 件事（优先级排序）

### 1. Mac 链路 mock 验证（立即，不依赖 4090）

```bash
python scripts/run_all.py --topic "系统流·SSS级觉醒" --episode ep01 --mock --skip-keyframes
```

- 验证 02→04→05→06 代码无 bug
- 发现问题立即修

### 2. 补阶段一必做的 3 个文件（Mac 可写）

- `scripts/07_qc.py`：质量检查
- `06_compose.py` 补合规水印烧录
- `docs/setup_4090.md`：4090 环境清单

### 3. 写 `tools/gen_ref.py`（Mac 可写代码，需 4090 运行）

- 依赖 ComfyUI API，Mac 上能写代码但要 4090 上跑
- 阶段一允许人工从 4-8 张候选中挑选

**阶段一不做的事**：Skill 封装、auto_bgm 素材库、auto_voice 音色库、自动发布——全部放阶段二/三。

---

## 明确删除的内容

- 所有时间估算（"2 周内"、"1-3 个月"）
- 阶段一硬搞 Skill 规范（会被工具形态绑架，应先跑通再封装）
- 手写 ComfyUI API JSON（4090 GUI 导出更稳）
- 阶段一内置 BGM/音色素材库（MVP 人工下即可）

## 明确新增的内容

- Skill 族架构（而非单一大 Skill）
- 合规自动化（AI 标识 + C2PA 水印，阶段一就做）
- `07_qc.py` 质量守门（阶段一就做）
- `recipe.yaml` 生成配方追溯
- Agent 需求对齐模板（阶段三核心交互）
