"""Local image-generation contract and a ComfyUI HTTP implementation."""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from app.config import ROOT


@dataclass(frozen=True)
class GenerationRequest:
    positive_prompt: str
    negative_prompt: str
    seed: int
    width: int
    height: int
    steps: int
    guidance_scale: float
    output_prefix: str


@dataclass(frozen=True)
class GeneratedImage:
    filename: str
    subfolder: str
    file_type: str


@dataclass(frozen=True)
class GenerationResult:
    images: tuple[GeneratedImage, ...]
    duration_seconds: float | None
    error: str | None = None


class ImageGenerator(Protocol):
    def prepare(self, request: GenerationRequest) -> dict: ...
    def submit(self, workflow: dict, request_id: str) -> None: ...
    def result(self, request_id: str) -> GenerationResult | None: ...
    def retrieve(self, image: GeneratedImage) -> bytes: ...


class ComfyUIAdapter:
    def __init__(self, base_url: str, template_path: Path | None = None):
        address = urlsplit(base_url)
        if address.scheme != "http" or address.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Use a localhost ComfyUI endpoint for this image generation trial")
        self.base_url = base_url.rstrip("/")
        self.template_path = template_path or ROOT / "workflows/comfyui/sdxl_base_api.json"

    def _request(self, path: str, body: dict | None = None, *, binary: bool = False):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(self.base_url + path, data=data)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urlopen(request, timeout=15) as response:
                content = response.read(32 * 1024 * 1024 + 1)
        except HTTPError as exc:
            error = exc.read(8192).decode("utf-8", errors="replace")
            raise RuntimeError(f"ComfyUI HTTP {exc.code}: {error}") from exc
        if len(content) > 32 * 1024 * 1024:
            raise ValueError("ComfyUI response exceeds the 32 MiB trial limit")
        return content if binary else json.loads(content)

    def prepare(self, request: GenerationRequest) -> dict:
        with self.template_path.open(encoding="utf-8") as file:
            workflow = json.load(file)
        workflow["2"]["inputs"]["text"] = request.positive_prompt
        workflow["3"]["inputs"]["text"] = request.negative_prompt
        workflow["4"]["inputs"].update(width=request.width, height=request.height, batch_size=1)
        workflow["5"]["inputs"].update(seed=request.seed, steps=request.steps, cfg=request.guidance_scale)
        workflow["7"]["inputs"]["filename_prefix"] = request.output_prefix
        return workflow

    def submit(self, workflow: dict, request_id: str) -> None:
        response = self._request("/prompt", {"prompt": workflow, "prompt_id": request_id})
        if response.get("prompt_id") != request_id or response.get("node_errors"):
            raise RuntimeError(f"ComfyUI did not accept the workflow: {response}")

    def result(self, request_id: str) -> GenerationResult | None:
        history = self._request(f"/history/{request_id}")
        entry = history.get(request_id)
        if entry is None:
            return None
        status = entry.get("status", {})
        messages = status.get("messages", [])
        stamps = {name: payload.get("timestamp") for name, payload in messages if isinstance(payload, dict)}
        start, end = stamps.get("execution_start"), stamps.get("execution_success") or stamps.get("execution_error")
        duration = (end - start) / 1000 if start is not None and end is not None else None
        if status.get("status_str") == "error":
            error = next((payload for name, payload in messages if name == "execution_error"), {})
            return GenerationResult((), duration, str(error.get("exception_message", "ComfyUI execution failed")))
        if not status.get("completed"):
            return None
        images = tuple(
            GeneratedImage(item["filename"], item.get("subfolder", ""), item["type"])
            for output in entry.get("outputs", {}).values()
            for item in output.get("images", [])
        )
        return GenerationResult(images, duration)

    def retrieve(self, image: GeneratedImage) -> bytes:
        query = urlencode({"filename": image.filename, "subfolder": image.subfolder, "type": image.file_type})
        return self._request(f"/view?{query}", binary=True)

    def system_stats(self) -> dict:
        return self._request("/system_stats")

    def queued_ids(self) -> set[str]:
        queue = self._request("/queue")
        return {item[1] for key in ("queue_running", "queue_pending") for item in queue.get(key, [])}

    def checkpoints(self) -> list[str]:
        info = self._request("/object_info/CheckpointLoaderSimple")
        return info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
