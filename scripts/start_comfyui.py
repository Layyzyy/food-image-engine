"""Launch the pinned local ComfyUI server with only built-in offline nodes."""

import os
from urllib.parse import urlsplit

from app.config import ROOT, Settings


def main() -> None:
    settings = Settings.load()
    address = urlsplit(settings.comfyui_url)
    if address.scheme != "http" or address.hostname not in {"127.0.0.1", "localhost"}:
        raise SystemExit("Set FARZII_COMFYUI_URL to a localhost HTTP address")
    python = ROOT / ".venv-comfy/bin/python"
    main_script = ROOT / ".comfyui/main.py"
    if not python.is_file() or not main_script.is_file():
        raise SystemExit("ComfyUI and its Python environment must be installed first")
    staging = settings.staging_path.resolve()
    output, temp, inputs = (staging / name for name in ("comfy-output", "comfy-temp", "comfy-input"))
    for path in (output, temp, inputs):
        path.mkdir(parents=True, exist_ok=True)
    print(f"ComfyUI PID {os.getpid()}, output {output}", flush=True)
    os.execv(str(python), [
        str(python), "-u", str(main_script),
        "--listen", "127.0.0.1", "--port", str(address.port or 8188),
        "--offline", "--disable-all-custom-nodes", "--disable-auto-launch",
        "--output-directory", str(output), "--temp-directory", str(temp),
        "--input-directory", str(inputs),
    ])


if __name__ == "__main__":
    main()
