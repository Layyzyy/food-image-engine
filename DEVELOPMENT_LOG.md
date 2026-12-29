# Development log

## December 23, 2026 — Phase 0, environment and feasibility

**Outcome.** The MacBook is suitable for a controlled local image-generation trial. Stable Diffusion XL 1.0 Base is the recommended first candidate, and Stable Diffusion 1.5 FP16 is the lighter option. The final choice depends on real images and performance results.

**Facts verified**

- MacBook Pro Apple M4, arm64, 10-core CPU and 10-core GPU, 16 GiB unified memory, Metal 4, macOS 27.0.1.
- 88 GiB free before setup and 87 GiB after setup.
- Python 3.12.12 available alongside the default Python 3.15.2. Established independent environments for application and image inference.
- Native Metal and MPS support confirmed. PyTorch 2.16.0 on MPS produced `[1.0, 4.0, 9.0]` from a squared tensor. The recommended GPU working set is ~11.84 GiB.
- Ollama 0.40.25 responded. mxbai-embed-large generated 1024-dimensional vectors and nomic-embed-text generated 768-dimensional vectors.
- No active ComfyUI service or installation found in inspected locations. No model checkpoints downloaded.
- The project directory started empty, so initialized a Git repository and ignore rules for secrets, database, logs, environments and generated assets.

**Decisions.** Use Python 3.12 for dependency compatibility, ComfyUI as a separate local GPU service and an independently testable Python application. Start with one requested model artifact and one GPU job at a time. Use official model and licence sources. Keep total initial trial at ten real images and permanent image storage on the intended Google Drive account after authorization.

**Files created.** [Environment report](docs/PHASE_0_ENVIRONMENT.md), [architecture](docs/ARCHITECTURE.md), [learning guide](docs/LEARNING_GUIDE.md), `.env.example`, ignored local `.env`, `.gitignore`, `.python-version`, `scripts/probe_mps.py`, `scripts/requirements-mps-probe.txt`, `workflows/comfyui/README.md`.

**Verification commands**

```sh
sw_vers
uname -m
df -h .
python3.12 --version
ollama list
.venv-comfy/bin/python scripts/probe_mps.py
```

**Limitations.** No real generation benchmark, no image-quality metrics, no Drive API authorization or storage quota check. ComfyUI installation and weight download require the planned Phase 2 setup approval. Read the feasibility report for the approximately 6.94 GB SDXL candidate, alternatives and memory/disk estimates.

**Next phase.** Implement and verify the initial catalog foundation, then request Phase 2 approval.

## December 23, 2026 — Phase 1, project and catalog foundation

**Outcome.** The local database and a name-only import/preview workflow are functional.

**Files created**

- `pyproject.toml`, `uv.lock` and `app/config.py` for the isolated, reproducible Python project.
- `app/database/connection.py` and `app/database/models.py` for SQLite connection configuration, foods, aliases, import provenance, image versions and variants.
- `alembic.ini`, `migrations/` and revision `907f679698f0` for explicit schema evolution.
- `app/services/normalization/names.py`, `app/services/catalog/master.py`, `app/services/imports/food_csv.py` and `app/cli.py` for conservative normalization, seed loading, preview, import and statistics.
- `datasets/starter_foods.csv`, `datasets/example_menu.csv`, `datasets/benchmark_foods.csv`, `datasets/matching_cases.csv` for curated starter input and future benchmark/calibration.
- `tests/test_foundation.py`, `README.md`, `storage/.gitkeep` and `logs/.gitkeep`.

**Important engineering choices**

SQLite WAL, foreign keys and serialized write transactions protect import consistency. Known alias keys map to a stable master food ID. A repeated seed will not replace existing identifiers or data. Imported unresolved names are provisional, with dietary type `Unknown` and review required. Normalization preserves meaningful preparation, protein, portion and region information, including Unicode letters and marks.

Each image version and each file variant has its own record, allowing independent Drive references, verification and version history. Constraints reject an active image without approval and reject a verified asset without nonempty verification metadata. The image availability check can only reuse approved active master variants and excludes restaurant-specific photographs. Existing pending versions are excluded from new generation candidate counts.

The 500 MB staging limit and private account are currently configuration. The actual storage manager, OAuth, job queue, reviewer and generation services will be implemented and verified in their own phases.

**Actual results**

| Check | Result |
| --- | --- |
| Migration | Applied revision 907f679698f0, Alembic check reports no schema drift |
| Starter catalog | 116 foods, 146 stored aliases, 12 categories |
| Starter dietary metadata | 87 Vegetarian, 18 Non-vegetarian, 3 Egg, 2 Vegan, 6 Unknown (review) |
| Seed repeated | 0 new foods, 0 new aliases |
| Available images in actual master DB | 0 |
| Representative CSV preview | 15 imported rows, 13 identities, 2 duplicates, 0 existing images, 13 missing images, 4 identity reviews, 9 planned new image candidates, 0 generation jobs |
| Duplicate-heavy 10,000-row CPU preview | ~0.047 s in one observed run; 1 food identity, 9,999 duplicates, 0 generation jobs |
| Automated tests | 23 passed, including concurrent imports, persistence, aliases, dietary/preparation identity separation, input validation, image registry constraints and preview behavior |

The 10,000-row input is a repeated-name test on the 116-food catalog. It does not measure unique-dish imports, semantic retrieval, generation, or menu onboarding at scale. Registry tests use synthetic fixture records only, verifying application logic without claiming real generated images or uploaded assets.

The included 40 labelled matching examples are authored development cases. Fuzzy/semantic precision, recall, incorrect-match rate, unmatched rate, dietary mismatch rate, generation success rate and average generation time will be measured when those services exist.

**Manual verification**

```sh
uv run farzii init-db
uv run farzii seed
uv run farzii stats
uv run farzii import-csv datasets/example_menu.csv --preview
uv run alembic check
uv run pytest -q
```

**Blockers and limitations.** Phase 1 is intentionally a name-only CLI foundation. No CSV-derived data has been inserted into the actual master database during preview testing. Full restaurant menu imports, image generation, external OAuth, Drive uploads, optimization, matching stages, API and dashboard are still pending. The Drive destination account is stored in the ignored local configuration and must be validated through the OAuth identity check when enabled.

**Next phase.** Approve the SDXL 1.0 Base 6.94 GB single-checkpoint download and ten-image benchmark, or approve the 2.13 GB SD 1.5 FP16 lightweight trial. No bulk generation proceeds until its separate explicit approval.

## December 23, 2026 — Phase 2, real local SDXL benchmark

**Outcome.** User approved the one SDXL checkpoint download, ComfyUI setup and ten-image trial. Installed the pinned ComfyUI release and generated exactly ten real 1024 × 1024 PNG images in the Mac's local MPS runtime.

**Verified setup.**

- SDXL checkpoint downloaded from the official pinned repository, 6,938,078,334 bytes, published SHA-256 matched. Checkpoint and CreativeML Open RAIL++-M licence are stored under ignored `.comfyui/models/checkpoints/`.
- ComfyUI v0.49.0 at commit `81ede5430d11d1b4020e8bf0d84fbf990896696e` runs on the existing isolated Python 3.12.12/PyTorch 2.16.0 environment. The API confirms the MPS device.
- The local server uses the offline and built-in-only settings. No paid inference endpoint was used.

**Files created or updated.**

- `app/services/generation/adapter.py`, `prompts.py`, `benchmark.py` and `workflows/comfyui/sdxl_base_api.json` implement the deterministic recipe-based prompts and local ComfyUI requests.
- `scripts/start_comfyui.py`, `scripts/benchmark_sdxl.py`, `scripts/report_benchmark.py` provide launch, controlled trial and reporting entry points.
- `migrations/versions/f5dffd2cde2d_image_model_registry.py` and `e37255fe19b8_allow_multi_gigabyte_model_sizes.py` add verified model provenance and support multi-gigabyte checkpoint sizes.
- `workflows/comfyui/requirements-v0.49.0-macos-arm64.txt` records the installed environment. `pyproject.toml` and `uv.lock` include Pillow.
- `tests/test_generation_benchmark.py` adds local workflow/prompt, path, image check, idempotence and history-parsing tests.
- [Phase 2 report](docs/PHASE_2_BENCHMARK.md), [learning guide](docs/LEARNING_GUIDE.md), [README](README.md) and architecture notes now describe the implemented inference workflow.
- `logs/sdxl_base_initial_10.json`, `logs/sdxl_base_initial_10_metrics.csv` and `logs/sdxl_base_initial_10_summary.json` contain actual trial results.

**Measured results.** 10 outputs from 10 requests, 10 basic technical checks passed. ComfyUI average generation time 119.84 seconds, total execution 19 minutes 58 seconds, end-to-end ten-case run 20 minutes 18 seconds. Sampled maximum process RSS 1.89 GiB and minimum available system memory 0.95 GiB; significant GPU/unified memory pressure limits concurrency. Originals total 17.34 MB. Preliminary visual screening finds two promising images, three requiring focused review and five requiring regeneration because of dish or presentation errors.

**Verification.** The benchmark re-run returned the prior ten records with one attempt per dish and no new output. Actual database contains ten image versions, ten pending original variant assets and one registered model. All ten require approval; none is uploaded. SQLite integrity passed and there are no foreign-key violations. The automated test suite now contains 29 passing tests, and Alembic checks show no schema drift.

**Important decision.** SDXL is the functioning local development model. Its measured execution is viable, but visual results require tighter prompts and dish-specific review before selecting a production bulk configuration. All original PNGs are preserved temporarily in the managed staging area while Drive remains unauthorized. The loaded inference models were freed after the trial.

**Manual verification**

```sh
uv run farzii stats
uv run pytest -q
uv run alembic check
uv run python scripts/report_benchmark.py
curl -fsS http://127.0.0.1:8188/system_stats
```

**Next phase.** Generalized persistent queue and prompt management, then review and image optimization. The tested ten-image allocation is exhausted; further generation and bulk work need the separate authorizations described in the specification.

## December 28, 2026 — Dilli Da Dhaba reference photo workflow

Farzii supplied the Zomato order page and confirmed permission to download, edit and reuse its photos. Comet and Instant Data Scraper were present. The extension showed partial tables, so the final inventory was verified directly against all 278 menu cards in 12 categories. The browser asset inventory supplied 111 authorized source thumbnails at 130 × 130, leaving 167 menu items without an attached photo.

Implemented a separate background compositing path with built-in ComfyUI nodes and macOS Vision foreground masks. AVIF, JPEG, PNG and WebP are decoded locally. After an initial neutral pass, the user requested food styling with textured surfaces, masalas and herbs. Two new sets were rendered locally in ComfyUI and used in all 111 reference edits. Six masks were corrected by hand where an automatic mask had clipped part of a plate or combo. Every styled export matched its recorded SHA-256 and passed the fully opaque foreground pixel comparison. The native thumbnail resolution and original source image have been preserved.

The fallback runner only considers menu rows without photos. The first seven drafts were restyled while preserving their original files. Subsequent SDXL jobs use the styled prompt at 640 × 640. These images require dish and portion review. The runtime manifest records progress, outputs, exact prompts and checksums. Local staging and the master database remain in use pending Drive authorization.

See [reference photo operations](docs/REFERENCE_PHOTOS.md) for workflow and artifact links.
