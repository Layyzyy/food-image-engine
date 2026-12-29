# ComfyUI workflows

The local Phase 2 benchmark uses the real SDXL Base checkpoint and the built-in
nodes in [sdxl_base_api.json](sdxl_base_api.json). The application fills the
positive and negative prompts, resolution, seed, sampling steps, CFG and unique
output prefix for each dish. This creates a separate reproducible API workflow
that is saved with the image.

The workflow uses one image per request, DPM++ 2M with the Karras scheduler,
VAE decoding and a PNG output. ComfyUI starts with the offline and built-in-only
flags. The installed environment is recorded in
[requirements-v0.49.0-macos-arm64.txt](requirements-v0.49.0-macos-arm64.txt).

The input is [benchmark_foods.csv](../../datasets/benchmark_foods.csv).
The initial approved budget is ten real images in total. The benchmark script
resumes the same recorded requests and skips existing compatible master imagery.
All results remain pending review and upload.

Launch in one terminal.

```sh
uv run python scripts/start_comfyui.py
```

Run the benchmark in another terminal, with the PID printed by the launch
script.

```sh
uv run python scripts/benchmark_sdxl.py --resolution 1024 --steps 20 --server-pid <COMFY_PID>
uv run python scripts/report_benchmark.py
```

Replace the PID placeholder with the running server's actual process ID.
