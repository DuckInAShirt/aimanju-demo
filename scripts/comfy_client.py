"""ComfyUI API 客户端封装

使用方式：
    client = ComfyClient()
    prompt_id = client.submit(workflow_json)
    outputs = client.wait(prompt_id)
    images = client.fetch_images(outputs, save_dir=Path("./out"))
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from common import ComfyConfig, get_logger

log = get_logger("comfy_client")


class ComfyError(RuntimeError):
    pass


class ComfyClient:
    def __init__(self, config: ComfyConfig | None = None):
        self.cfg = config or ComfyConfig()
        self.client_id = str(uuid.uuid4())

    # --- 低层 HTTP ---

    def _post(self, path: str, payload: dict) -> dict:
        url = f"{self.cfg.base_url}{path}"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except Exception as e:
            raise ComfyError(f"POST {url} failed: {e}") from e

    def _get(self, path: str) -> Any:
        url = f"{self.cfg.base_url}{path}"
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.loads(r.read())
        except Exception as e:
            raise ComfyError(f"GET {url} failed: {e}") from e

    def _get_raw(self, path: str) -> bytes:
        url = f"{self.cfg.base_url}{path}"
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception as e:
            raise ComfyError(f"GET raw {url} failed: {e}") from e

    # --- 高层 API ---

    def ping(self) -> bool:
        try:
            self._get("/system_stats")
            return True
        except ComfyError:
            return False

    def submit(self, workflow: dict) -> str:
        """提交工作流，返回 prompt_id"""
        resp = self._post(
            "/prompt", {"prompt": workflow, "client_id": self.client_id}
        )
        if "prompt_id" not in resp:
            raise ComfyError(f"Submit failed: {resp}")
        return resp["prompt_id"]

    def wait(self, prompt_id: str, timeout: int = 1800, poll: float = 2.0) -> dict:
        """轮询至任务完成，返回 outputs"""
        t0 = time.time()
        while time.time() - t0 < timeout:
            hist = self._get(f"/history/{prompt_id}")
            if prompt_id in hist:
                entry = hist[prompt_id]
                status = entry.get("status", {})
                if status.get("status_str") == "error":
                    raise ComfyError(f"Workflow error: {status.get('messages')}")
                return entry.get("outputs", {})
            time.sleep(poll)
        raise TimeoutError(f"ComfyUI task {prompt_id} timed out after {timeout}s")

    def fetch_images(self, outputs: dict, save_dir: Path) -> list[Path]:
        """从 outputs 里提取所有图片并下载到 save_dir"""
        save_dir.mkdir(parents=True, exist_ok=True)
        saved: list[Path] = []
        for node_id, node_out in outputs.items():
            for img in node_out.get("images", []):
                params = urllib.parse.urlencode(
                    {
                        "filename": img["filename"],
                        "subfolder": img.get("subfolder", ""),
                        "type": img.get("type", "output"),
                    }
                )
                blob = self._get_raw(f"/view?{params}")
                out_path = save_dir / img["filename"]
                out_path.write_bytes(blob)
                saved.append(out_path)
        return saved

    def submit_and_wait(
        self, workflow: dict, save_dir: Path, timeout: int = 1800
    ) -> list[Path]:
        pid = self.submit(workflow)
        log.info(f"submitted prompt_id={pid}")
        outputs = self.wait(pid, timeout=timeout)
        return self.fetch_images(outputs, save_dir)


# --- 工作流模板辅助 ---

def load_workflow(name: str) -> dict:
    """从 workflows/ 加载 API 格式工作流 JSON"""
    from common import WORKFLOWS_DIR
    path = WORKFLOWS_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"Workflow JSON not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def set_node_input(workflow: dict, node_id: str, key: str, value: Any) -> None:
    """便捷设置某节点的输入参数"""
    if node_id not in workflow:
        raise KeyError(f"Node {node_id} not in workflow")
    workflow[node_id].setdefault("inputs", {})[key] = value


def find_node_by_class(workflow: dict, class_type: str) -> list[str]:
    """按 class_type 查找节点 id（如 'KSampler', 'CLIPTextEncode'）"""
    return [
        nid for nid, node in workflow.items()
        if node.get("class_type") == class_type
    ]
