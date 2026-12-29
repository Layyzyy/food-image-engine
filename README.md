# Farzii AI Food Image Engine

Farzii is a local tool for importing restaurant menus, normalizing dish names, and preparing food images for review. It uses SQLite for the catalog and runs image generation and background compositing through a local ComfyUI server.

## Quick start

Install [Git](https://git-scm.com/downloads) and [uv](https://docs.astral.sh/uv/getting-started/installation/). The project uses Python 3.12. If you do not have it, `uv python install 3.12` installs an isolated interpreter.

```sh
git clone https://github.com/Layyzyy/farzii-food-image-engine.git
cd farzii-food-image-engine
uv sync --locked --python 3.12
cp -n .env.example .env
uv run farzii init-db
uv run farzii seed
uv run farzii stats
```

The starter catalog has **116 dishes and 146 aliases**. A fresh database starts with zero image versions and zero imported rows. Rerunning the seed preserves existing catalog entries.

### Preview or import a menu

```sh
uv run farzii import-csv datasets/example_menu.csv --preview
uv run farzii import-csv path/to/your_menu.csv
```

Use a UTF-8 CSV with a single recognized name column, such as `food_name`, `name`, or `menu_item`. The sample preview reports 15 rows, 13 unique dishes, and two duplicate rows. The preview leaves the database untouched. An import records the original dish name and flags unresolved identities for review. The importer accepts up to 10,000 rows and 10 MiB per file.

### Run checks

After initializing and seeding the database, run:

```sh
uv run pytest -q
uv run alembic check
```

Catalog setup, CSV imports, and tests require neither ComfyUI nor a model checkpoint.

## Optional image setup on Apple Silicon

Use an Apple Silicon Mac with [Xcode Command Line Tools](https://developer.apple.com/xcode/resources/). The image workflow was tested on an Apple M4 with 16 GB of unified memory. ComfyUI uses its own Python environment.

```sh
git clone --branch v0.49.0 --single-branch --depth 1 https://github.com/Comfy-Org/ComfyUI.git .comfyui
uv venv --python 3.12 .venv-comfy
uv pip install --python .venv-comfy/bin/python -r workflows/comfyui/requirements-v0.49.0-macos-arm64.txt
.venv-comfy/bin/python scripts/probe_mps.py
```

The probe should report `MPS available: True`. Start the local service in one terminal from the project root:

```sh
uv run python scripts/start_comfyui.py
```

From another terminal, run `curl -fsS http://127.0.0.1:8188/system_stats` to check the service. The launcher binds to localhost, uses built-in nodes, and stages outputs under `storage/staging/`.

### Edit the background of an existing photo

With ComfyUI running, supply a photo you have permission to edit:

```sh
uv run python scripts/edit_reference_background.py path/to/food.jpg
```

Use `--backdrop path/to/background.jpg` to provide a backdrop. Use `--mask path/to/mask.png` to supply a mask if automatic segmentation misses part of the dish. The command prints the edited file path and records its provenance. This workflow uses ComfyUI compositing and local macOS foreground detection. It does not load SDXL.

### Generate the 10-dish SDXL benchmark

SDXL Base is a **6.94 GB** download. Plan for 10–15 GiB of total local disk space with dependencies. Review the [checkpoint and checksum](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/3506b228e6ab1717a22b9501ce32a2e9ebbd9ad5/sd_xl_base_1.0.safetensors) and the [CreativeML Open RAIL++-M model license](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/LICENSE.md) before download.

From the project root:

```sh
checkpoint=.comfyui/models/checkpoints/sd_xl_base_1.0.safetensors
mkdir -p .comfyui/models/checkpoints
if [ ! -f "$checkpoint" ]; then
  curl --fail --location --retry 3 --output "$checkpoint.part" \
    https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/3506b228e6ab1717a22b9501ce32a2e9ebbd9ad5/sd_xl_base_1.0.safetensors &&
  printf '%s  %s\n' 31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b "$checkpoint.part" | shasum -a 256 -c &&
  mv "$checkpoint.part" "$checkpoint"
fi
```

With ComfyUI running and the database seeded:

```sh
uv run python scripts/benchmark_sdxl.py
uv run python scripts/report_benchmark.py
```

The benchmark uses one 1024 × 1024 image per dish and fixed seeds. It saves prompts, timings, and checksums in `logs/`, stages originals in `storage/staging/comfy-output/`, and retains the request IDs for interrupted runs. Image records start pending review. See the [benchmark results](docs/PHASE_2_BENCHMARK.md) for measured performance and quality issues.

## Data and storage

- `datasets/starter_foods.csv` contains an independently authored starter dataset. Restaurant-specific food data needs review before use.
- `datasets/example_menu.csv` demonstrates aliases, duplicates, and names requiring review.
- `datasets/benchmark_foods.csv` lists the 10 benchmark dishes. `datasets/matching_cases.csv` contains synthetic matching cases.
- Use `.env.example` as the configuration reference. The local `.env`, database, photos, archives, logs, environments, and model weights are excluded from Git.
- The current checkout stores assets locally. Automated Google Drive OAuth and upload verification, semantic matching, and production delivery remain planned.

## More documentation

- [Architecture and storage plan](docs/ARCHITECTURE.md)
- [Reference photo editing and menu drafts](docs/REFERENCE_PHOTOS.md)
- [Model and hardware feasibility](docs/PHASE_0_ENVIRONMENT.md)
- [Learning guide](docs/LEARNING_GUIDE.md)
- [Development log](DEVELOPMENT_LOG.md)
