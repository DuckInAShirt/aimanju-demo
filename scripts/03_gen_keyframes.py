"""03_gen_keyframes.py - ComfyUI 批量关键帧生成

用法：
    python scripts/03_gen_keyframes.py --episode ep01

输入：
    - episodes/ep01.yaml
    - workflows/keyframe_anime.json（Task 5 产出，ComfyUI API 格式）

输出：
    - output/ep01/keyframes/shot_01.png ~ shot_NN.png
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from comfy_client import ComfyClient, ComfyError, find_node_by_class, load_workflow, set_node_input
from common import episode_dir, get_logger, load_episode, PROJECT_ROOT

log = get_logger("gen_keyframes")

# ---------- 节点查找与注入 ----------


def _find_sampler_node(workflow: dict) -> str:
    """查找 KSampler 节点 ID."""
    nodes = find_node_by_class(workflow, "KSampler")
    if not nodes:
        raise ValueError("No KSampler node found in workflow. Please check keyframe_anime.json")
    return nodes[0]


def _find_prompt_nodes(workflow: dict) -> tuple[str | None, str | None]:
    """通过 KSampler 的 positive/negative 连线找到对应的 CLIPTextEncode 节点."""
    sampler_id = _find_sampler_node(workflow)
    sampler = workflow[sampler_id]
    inputs = sampler.get("inputs", {})

    pos_node = None
    neg_node = None

    # positive 输入格式：[node_id, output_index]
    pos_conn = inputs.get("positive")
    if pos_conn and isinstance(pos_conn, list) and len(pos_conn) >= 1:
        pos_node = pos_conn[0]

    neg_conn = inputs.get("negative")
    if neg_conn and isinstance(neg_conn, list) and len(neg_conn) >= 1:
        neg_node = neg_conn[0]

    return pos_node, neg_node


def _find_latent_node(workflow: dict) -> str | None:
    """查找 EmptyLatentImage 节点 ID."""
    nodes = find_node_by_class(workflow, "EmptyLatentImage")
    return nodes[0] if nodes else None


def inject_prompt(workflow: dict, prompt: str, negative: str = "") -> None:
    """将 prompt / negative 注入 workflow 的对应节点."""
    pos_node, neg_node = _find_prompt_nodes(workflow)

    if pos_node is None:
        raise ValueError("Could not find positive prompt (CLIPTextEncode) node")

    workflow[pos_node]["inputs"]["text"] = prompt
    log.debug(f"injected positive prompt into node {pos_node}")

    if neg_node and negative:
        workflow[neg_node]["inputs"]["text"] = negative
        log.debug(f"injected negative prompt into node {neg_node}")


def inject_size(workflow: dict, width: int, height: int) -> None:
    """注入 latent 尺寸."""
    latent_node = _find_latent_node(workflow)
    if latent_node is None:
        log.warning("No EmptyLatentImage node found, skipping size injection")
        return
    workflow[latent_node]["inputs"]["width"] = width
    workflow[latent_node]["inputs"]["height"] = height
    log.debug(f"injected size {width}x{height} into node {latent_node}")


def inject_seed(workflow: dict, seed: int) -> None:
    """注入随机种子到 KSampler."""
    sampler_id = _find_sampler_node(workflow)
    workflow[sampler_id]["inputs"]["seed"] = seed
    log.debug(f"injected seed {seed} into node {sampler_id}")


# ---------- 辅助 ----------


def shot_type_hint(shot_type: str, camera: str) -> str:
    """根据 shot_type 和 camera 生成额外的 prompt 片段."""
    hints = []
    if shot_type == "close_up":
        hints.append("close-up portrait, detailed facial expression")
    elif shot_type == "medium":
        hints.append("medium shot, upper body")
    elif shot_type == "wide":
        hints.append("wide shot, full scene, background visible")
    elif shot_type == "overhead":
        hints.append("overhead view, top-down perspective")

    if camera == "zoom_in":
        hints.append("intense focus, dramatic tension")
    elif camera == "zoom_out":
        hints.append("expanding view, revealing surroundings")
    elif camera in ("pan_left", "pan_right"):
        hints.append("horizontal composition, scenic layout")

    return ", ".join(hints)


# ---------- 主流程 ----------


def gen_keyframes(episode_id: str, workflow_name: str = "keyframe_anime.json") -> list[Path]:
    log.info(f"generating keyframes episode={episode_id}")

    ep = load_episode(episode_id)
    shots = ep.get("shots", [])
    if not shots:
        raise ValueError("No shots found")

    # 加载工作流模板
    try:
        workflow_template = load_workflow(workflow_name)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"{exc}\n"
            f"Hint: Task 5 (ComfyUI workflow) not done yet. "
            f"Please export API-format JSON from ComfyUI to workflows/{workflow_name} first."
        ) from exc

    base_style = ep.get("base_style", "")
    negative = ep.get("negative", "")
    resolution = ep.get("resolution", [720, 1280])
    width, height = resolution[0], resolution[1]

    client = ComfyClient()
    if not client.ping():
        raise RuntimeError(
            f"ComfyUI not reachable at {client.cfg.base_url}. "
            f"Please start ComfyUI first: cd ~/ComfyUI && python main.py"
        )

    out_dir = episode_dir(episode_id)
    keyframes_dir = out_dir / "keyframes"
    keyframes_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: list[Path] = []
    total = len(shots)

    for i, shot in enumerate(shots, 1):
        sid = shot.get("id", i)
        shot_prompt = shot.get("prompt", "")
        shot_type = shot.get("shot_type", "medium")
        camera = shot.get("camera", "static")

        # 构造完整 prompt
        hint = shot_type_hint(shot_type, camera)
        full_prompt = f"{base_style}, {shot_prompt}"
        if hint:
            full_prompt += f", {hint}"

        seed = sid * 10000 + random.randint(0, 9999)

        log.info(f"[{i}/{total}] shot_{sid:02d} prompt={full_prompt[:80]}... seed={seed}")

        # 注入工作流
        workflow = {k: dict(v) for k, v in workflow_template.items()}
        # 深拷贝 inputs 字典，避免修改模板
        for nid in workflow:
            if "inputs" in workflow[nid]:
                workflow[nid]["inputs"] = dict(workflow[nid]["inputs"])

        inject_prompt(workflow, full_prompt, negative)
        inject_size(workflow, width, height)
        inject_seed(workflow, seed)

        # 提交并下载（带重试）
        save_dir = keyframes_dir / f"shot_{sid:02d}_tmp"
        save_dir.mkdir(exist_ok=True)

        for attempt in range(2):
            try:
                images = client.submit_and_wait(workflow, save_dir=save_dir, timeout=600)
                if not images:
                    raise ComfyError("No images returned")

                # 重命名为标准名称
                target_path = keyframes_dir / f"shot_{sid:02d}.png"
                # ComfyUI 可能返回多个图片，取第一张
                src = images[0]
                src.rename(target_path)
                saved_paths.append(target_path)
                log.info(f"  saved: {target_path}")

                # 清理临时目录
                if save_dir.exists():
                    import shutil
                    shutil.rmtree(save_dir, ignore_errors=True)
                break
            except Exception as exc:
                log.warning(f"  attempt {attempt + 1} failed: {exc}")
                if attempt == 1:
                    raise RuntimeError(f"Failed to generate shot_{sid:02d} after 2 attempts") from exc
                # 重试前换 seed
                workflow = {k: dict(v) for k, v in workflow_template.items()}
                for nid in workflow:
                    if "inputs" in workflow[nid]:
                        workflow[nid]["inputs"] = dict(workflow[nid]["inputs"])
                inject_prompt(workflow, full_prompt, negative)
                inject_size(workflow, width, height)
                inject_seed(workflow, seed + 1)

    log.info(f"all {len(saved_paths)} keyframes saved to {keyframes_dir}")
    return saved_paths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", default="ep01", help="分集 id")
    ap.add_argument("--workflow", default="keyframe_anime.json", help="ComfyUI 工作流 JSON 文件名")
    args = ap.parse_args()
    gen_keyframes(args.episode, args.workflow)


if __name__ == "__main__":
    main()
