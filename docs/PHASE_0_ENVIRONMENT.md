# Phase 0 — Environment and feasibility

Inspected on December 23, 2026 on the MacBook in the Farzii workspace. The proposed system performs text and image inference on the Mac, uses the existing Google Drive account for permanent storage, and uses standard no-cost API quotas.

This document preserves the Phase 0 feasibility snapshot. See the [Phase 2 benchmark](PHASE_2_BENCHMARK.md) for the subsequent approved installation and real results.

## 1. Environment measured on this Mac

| Component | Observed result |
| --- | --- |
| Computer | MacBook Pro, Mac16,1 |
| Operating system | macOS 27.0.1 (26A434) |
| Architecture | arm64, Apple Silicon |
| Chip | Apple M4, 10 CPU cores (4 performance, 6 efficiency) |
| GPU | Integrated Apple M4, 10 GPU cores |
| Unified memory | 16 GiB (17,179,869,184 bytes) |
| Metal | Metal 4, native Metal device accessible |
| Native MPS | Supported, recommended working set 12,713,115,648 bytes (~11.84 GiB) |
| PyTorch MPS | PyTorch 2.16.0 built with MPS, available, successful GPU arithmetic |
| Disk | 460 GiB data volume, initially 88 GiB available, 87 GiB after dependency setup |
| Memory pressure at inspection | 80% system-wide memory free according to macOS, ~674 MB of encrypted swap in use |
| Default Python | Homebrew 3.15.2, arm64 |
| Compatible installed Python | Homebrew 3.12.12, arm64 (also 3.11.14, 3.13.7 and 3.14.3 installed) |
| Project Python | 3.12.12 in `.venv` |
| Image-runtime Python | 3.12.12 in `.venv-comfy` |
| SQLite | 3.54.1 |
| Xcode CLI tools | Installed at `/Library/Developer/CommandLineTools` |
| Git | 2.52.0 |
| uv | 0.9.17 |
| Ollama | 0.40.25, localhost API responsive |
| ComfyUI | No running API on port 8188 and no installation found in common application/project locations or Spotlight results |
| Workspace before setup | Empty, no existing Git repository |

Apple Silicon uses a shared memory pool for the CPU and GPU. The recommended Metal working set is lower than 16 GiB and is a guideline for GPU resources. The OS and other processes also consume that pool. The hardware is capable of MPS acceleration. [Apple MPS documentation](https://developer.apple.com/metal/pytorch/)

The default Python 3.15 can have ecosystem compatibility gaps. ComfyUI recommends Python 3.12–3.14 and supports Apple Silicon through MPS. Python 3.12 is already available and has successful package and GPU probes. The project uses separate environments so heavy model dependencies remain isolated from the application. [ComfyUI system requirements](https://docs.comfy.org/installation/system_requirements)

### Actual GPU smoke test

```text
PyTorch 2.16.0
MPS built: True
MPS available: True
MPS operation: [1.0, 4.0, 9.0]
Recommended working set bytes: 12713115648
```

This verifies real execution of a tensor operation on the Apple GPU. Image-model loading, image generation speed, memory peaks and image quality still require the Phase 2 checkpoint benchmark.

The application environment occupies approximately 31 MiB and the PyTorch environment approximately 627 MiB at this stage. These measurements exclude future ComfyUI dependencies and model weights.

## 2. Existing local Ollama models

| Model | Installed size | Actual check | Planned use |
| --- | ---: | --- | --- |
| mxbai-embed-large:latest | 669 MB | Two vectors, 1024 dimensions, ~1.07 s including load | Primary semantic candidate search |
| nomic-embed-text:latest | 274 MB | Two vectors, 768 dimensions, ~0.69 s including load | Optional lighter embedding alternative |
| qwen2.5-coder:7b | 4.7 GB | Installed | Optional structured text assistance |
| llama3.2:3b | 2.0 GB | Installed | Optional text assistance after licence review |

Both embedding calls used a two-dish request with keep-alive set to zero. Ollama reported no loaded runners before testing. The timing is a single observed API call per model and cannot establish steady-state throughput. Embedding dimensions and model versions must be part of the cache key.

Mixedbread and Nomic publish Apache 2.0 embedding model cards. Verify the exact local manifests before production. [Mixedbread model card](https://huggingface.co/mixedbread-ai/mxbai-embed-large-v1) · [Nomic model card](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5)

## 3. Image model recommendation

**First benchmark candidate — Stable Diffusion XL 1.0 Base.** Use its single safetensors checkpoint with ComfyUI, MPS, one image at a time and a 1024 × 1024 target. Start with one controlled generation, observe memory pressure, then complete the ten-dish benchmark at a common resolution that runs reliably. The base model supports standalone inference and avoids the separate refiner download.

**Lightweight fallback — Stable Diffusion 1.5, FP16.** Use a 512 × 512 workflow if SDXL is unstable on 16 GiB. This has a smaller checkpoint and less activation memory. A 1024 rendition derived from 512 pixels would be explicitly marked as upscaled and cannot add original detail.

| Candidate | Approximate downloadable weights | Local storage budget* | Unified/working memory planning estimate* | Expected trade-off |
| --- | ---: | ---: | --- | --- |
| SDXL 1.0 Base | 6.94 GB (6.46 GiB) | 10–15 GiB total | ~9–13 GiB model/runtime pressure depending on resolution and offload | Native 1024 detail, mature ComfyUI support, conventional negative prompts |
| SD 1.5 FP16 | 2.13 GB (1.98 GiB) | 5–9 GiB total | ~4–8 GiB model/runtime pressure at 512 | Faster/lighter, less detail and weaker prompt following |
| FLUX.1 Schnell BF16 | ~23.8 GB diffusion weights; ~30–35 GB combined with encoders/VAE | 35–45 GiB total | Full weights exceed the entire Mac memory before activations | Strong prompt following, few steps, unsuited in full precision |
| FLUX.1 Schnell quantized | Depends on exact 4/8-bit artifacts and encoders | ~15–30 GiB total, estimate | Potentially workable with aggressive offload; MPS compatibility and speed unverified | Additional quantization/node dependencies and potential quality loss |
| FLUX.2 Klein 4B | 7.75 GB diffusion weights plus encoder and VAE | ~18–25 GiB combined estimate | Publisher describes ~13 GB GPU memory on discrete hardware | Commercial Apache 2.0 model, limited headroom on this Mac |

*Total budgets include approximate dependency/cache overhead and 500 MB staging. Runtime ranges are engineering estimates, excluding dynamic macOS workload and reflecting unknown ComfyUI allocations. They are not measured peak RAM. Verify model requirements and free disk again before the approved download. Metal does not have the same FP8/bitsandbytes support as CUDA, so a CUDA-specific quantization configuration should not be assumed to run on MPS.

Sources for models and exact downloadable base checkpoints

- [SDXL model card](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0) and [6.94 GB checkpoint with SHA-256](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/3506b228e6ab1717a22b9501ce32a2e9ebbd9ad5/sd_xl_base_1.0.safetensors).
- [ComfyUI SD 1.5 archive](https://huggingface.co/Comfy-Org/stable-diffusion-1.5) and [2.13 GB FP16 artifact](https://huggingface.co/Comfy-Org/stable-diffusion-1.5/blob/main/v1-5-pruned-emaonly-fp16.safetensors).
- [FLUX.1 Schnell model card](https://huggingface.co/black-forest-labs/FLUX.1-schnell) (12 billion parameters).
- [FLUX.2 Klein 4B model card](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) and [model files](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B/tree/main).

No production generation model has been selected yet. The recommendation is a candidate to benchmark. There is no measured Indian-food accuracy or throughput result for any candidate on this Mac.

## 4. Resource and storage estimates

- Plan for one generation job at a time, batch size one. Avoid keeping a loaded Ollama LLM in memory while ComfyUI is sampling.
- Keep a single downloaded candidate checkpoint initially. Allow at least the stated disk budget and adequate additional free space for macOS swap.
- Use 1024 master WebP if supported, 512 app WebP, 256 thumbnail and the original generation. App target size is 50–150 KB where feasible. File sizes and WebP quality will be measured.
- Set the staging limit to 500 MB. The Phase 5 worker will count staged ComfyUI outputs, pending uploads, unfinished jobs and preview cache, reserve room before generation, and pause when full.
- Example permanent storage estimate at 3 MB combined per version is about 1.5 GB per 500 images, 3 GB per 1,000 and 30 GB per 10,000. Retained originals, rejected versions and backups increase that. Actual bytes depend on image content and encoder settings.
- The user reports roughly 5 TB available in the intended account. Phase 5 must check `about.get` against the locally configured expected account and read actual quota. [Drive about resource](https://developers.google.com/workspace/drive/api/reference/rest/v3/about)
- 10,000 normalized 1024-dimensional float32 embeddings require about 41 MB of vector data (10,000 × 1024 × 4 bytes), plus index and database overhead. Cache vectors for unique dishes, and cache menu queries by normalized key, metadata and model version.

Illustrative timing depends on the measured per-image average. If it were 60 seconds, 500 new images would require roughly 8.3 GPU hours, excluding retries, optimization and review. The live estimate is currently null because no actual image timing exists.

## 5. Proposed architecture

[Architecture and Drive-first asset lifecycle](ARCHITECTURE.md) contains the component diagram, data model, reuse invariants, Google Drive verification and recovery design. The initial project implements the catalog and name-only import foundation. Model execution, jobs, approval, permanent upload, API and dashboard are later phases.

## 6. Dependencies

| Component | Library or tool | Status / purpose |
| --- | --- | --- |
| Foundation | Python 3.12, SQLite, SQLAlchemy 2.1.10, Alembic 1.20.1 | Installed and tested, schema persistence and migrations |
| Configuration | python-dotenv 1.2.4 | Installed, local account and service configuration |
| Tests | pytest 9.2.0 | Installed, foundation test suite |
| GPU | PyTorch 2.16.0, NumPy 2.5.5 | Installed in separate environment, MPS arithmetic verified |
| Inference | ComfyUI, torchvision/torchaudio if required | Planned, local checkpoint workflows |
| Text/HTTP | Existing Ollama, httpx | Ollama reachable, Python HTTP adapter planned |
| CSV/Excel/Sheets | csv (stdlib), openpyxl, google-api-python-client | CSV ready, Excel/authorized Google Sheets planned |
| Matching | RapidFuzz, NumPy, SQLite embedding records | Planned |
| Image analysis | Pillow, ImageHash, optional local vision adapter | Planned |
| Drive | google-api-python-client, google-auth, google-auth-oauthlib, optional macOS Keychain/keyring | Planned |
| API | FastAPI, uvicorn, Pydantic, python-multipart, configurable auth and limiter | Planned |
| Dashboard | Streamlit | Planned |
| Quality | pytest integration fixtures and HTTP mock adapters | Later phase tests planned |

The locked foundation dependencies are in `uv.lock`; keep ComfyUI's selected revision and its installed dependencies independently reproducible. Install later application dependencies as their services are implemented.

## 7. Commercial licence and cost

SDXL 1.0 uses CreativeML Open RAIL++-M and SD 1.5 uses CreativeML OpenRAIL-M. Their terms permit commercial uses subject to their use restrictions, distribution provisions and other conditions. Preserve the licence, source revision and checkpoint digest. Model weights and program code have separate licences. [SDXL licence](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/LICENSE.md) · [SD 1.5 licence](https://huggingface.co/spaces/CompVis/stable-diffusion-license)

FLUX.1 Schnell and the FLUX.2 Klein 4B variant are provided under Apache 2.0 with their applicable model requirements/usage terms. Do not substitute the non-commercial FLUX.1 Dev family or FLUX.2 Klein 9B by accident. Verify any replacement or quantized artifact's licence and lineage. [FLUX.1 Schnell](https://huggingface.co/black-forest-labs/FLUX.1-schnell) · [FLUX.2 Klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B)

ComfyUI is GPLv3 and permits commercial use. Keep the engine process separate and communicate through its local HTTP API. Review redistribution obligations if shipping the software or modifications. [ComfyUI licence](https://github.com/Comfy-Org/ComfyUI/blob/master/LICENSE)

The planned Drive integration uses the Google Workspace Standard Tier, with no Cloud Billing account required. Stay within published quotas, throttle requests when limited, and avoid the paid Scaled Tier. [Drive quotas](https://developers.google.com/workspace/drive/api/guides/quotas) · [Workspace pricing tiers](https://developers.google.com/workspace/guides/quota-pricing)

No paid AI APIs, subscriptions, cloud GPU or new storage purchases are needed for this design. Current local inference setup has no AI API fees. Generated representative images require human authenticity review and provenance metadata. Drive URLs remain private.

## 8. Roadmap

| Phase | Deliverable | Verification gate | Status |
| --- | --- | --- | --- |
| 0 | Environment, feasibility, hardware and model choice | Native MPS and PyTorch test, Ollama probe, licence/weights research | Complete |
| 1 | Project, relational database, starter dataset, conservative name import | Migrations, seed idempotence, preview, persistence, concurrent imports | Foundation complete |
| 2 | ComfyUI local inference proof of concept | User approves exact model download; generate ten real test images with recorded benchmarks | Approval needed |
| 3 | Deterministic prompts, model adapter, job queue | Persisted job/attempts, leases, pause/resume, retry, cancellation, dedup keys | Planned |
| 4 | Validation, image review and WebP variants | Corruption/duplicate tests, human review, correct dimensions, versioning | Planned |
| 5 | Drive-first storage and versioned backups | User authorizes expected Google account; upload, verify, commit, clean, retrieve, restore | Planned |
| 6 | Multi-stage restaurant matching | Test calibrated on labelled cases and real verified menus, dietary/preparation gates | Planned |
| 7 | FastAPI | Swagger, validation, pagination, authentication, local-only defaults, real service calls | Planned |
| 8 | Dashboard | Seven requested pages backed by actual API/registry data | Planned |
| 9 | Testing, performance and optimization | Integration mocks clearly labelled, real end-to-end run, quality and match metrics | Planned |
| 10 | Documentation and Farzii integration | Reproducible install, backup restore, backend mapping contract and operating guide | Planned |

The initial generation allocation is ten real images in total. If SDXL is unsuitable, select an alternative and get approval before any additional model download or images beyond that allocation. Explicit approval is required before bulk generation of 500–1,000 images.

## 9. Specific risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Unified memory pressure, thermal throttling, GPU operator failure | Benchmark single images, use stable native MPS operators, close heavy runners, monitor peak allocations and system memory, reduce resolution or evaluate SD 1.5 |
| Poor representation of specific regional dishes or dietary errors | Curated ingredients and rendering instructions, characteristic presentation, human review, diet and prep gates, uncertainty queue |
| Similar dish names and regional ambiguity | Exact IDs/curated aliases first, preserve original and quantity, fuzzy/semantic only with explicit compatibility and calibration |
| Images consumed or queued repeatedly by parallel onboarding | Persist transactionally with unique active job keys and master lookup; retries resume same job |
| Model or workflow changes make assets irreproducible | Record checkpoint hash, revision, seed, workflow, prompt and parameters |
| Disk fill during Drive failures | Bounded staging, upload retries, durable metadata, pause generation and recover without deleting pending files |
| Lost network or ambiguous upload response | Reserve remote file ID in SQLite, retry idempotently, verify content and commit before cleanup |
| Refresh token expires or the wrong Google account signs in | Secure token storage, explicit account check, clear status and reauthorization only when necessary |
| Free Drive quotas or storage full | Backoff, incremental sync, quota inspection, no paid tier auto-enrollment |
| Mac is lost | Consistent SQLite backups with remote verification and documented restoration |
| Direct Drive links unreliable for app traffic | Deliver authenticated previews locally; maintain a separate production delivery adapter |
| Prototype matching data too small for trustworthy thresholds | Use labelled difficult cases and verified menu data; measure precision, recall, incorrect rate, unmatched rate and dietary mismatch rate |
| Generic photographs mislead customers | Mark provenance and the representative-image notice; prioritize authorized restaurant-provided photos |

## 10. Commands and next steps

Current verified foundation commands

```sh
cd ~/farzii-food-image-engine
uv sync --python /opt/homebrew/bin/python3.12
uv run farzii init-db
uv run farzii seed
uv run farzii stats
uv run farzii import-csv datasets/example_menu.csv --preview
uv run pytest -q
uv run alembic check
.venv-comfy/bin/python scripts/probe_mps.py
ollama list
```

Expected results are documented in the [README](../README.md) and [development log](../DEVELOPMENT_LOG.md).

Phase 2 setup commands, to run after model setup approval and checking free space. The following illustrates the manual installation using the existing isolated Python environment. The current stable release at inspection is v0.49.0. Confirm package compatibility and record the selected commit before generation. If recreating the GPU probe environment, first run the two commands below. [Official manual installation](https://docs.comfy.org/installation/manual_install) · [ComfyUI v0.49.0 release](https://github.com/Comfy-Org/ComfyUI/releases/tag/v0.49.0)

```sh
test -d .venv-comfy || uv venv --python /opt/homebrew/bin/python3.12 .venv-comfy
uv pip install --python .venv-comfy/bin/python -r scripts/requirements-mps-probe.txt
git clone --branch v0.49.0 --single-branch https://github.com/Comfy-Org/ComfyUI.git .comfyui
# Record the checked-out stable release revision.
git -C .comfyui rev-parse HEAD
uv pip install --python .venv-comfy/bin/python -r .comfyui/requirements.txt
.venv-comfy/bin/python scripts/probe_mps.py
```

The suggested **6.94 GB SDXL download requires explicit approval**. Once approved, download only the named, pinned single checkpoint and verify its known SHA-256. These commands are provided for the approved future setup.

```sh
mkdir -p .comfyui/models/checkpoints
curl --fail --location --retry 3 \
  --output .comfyui/models/checkpoints/sd_xl_base_1.0.safetensors.part \
  https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/3506b228e6ab1717a22b9501ce32a2e9ebbd9ad5/sd_xl_base_1.0.safetensors
echo '31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b  .comfyui/models/checkpoints/sd_xl_base_1.0.safetensors.part' | shasum -a 256 -c &&
  mv .comfyui/models/checkpoints/sd_xl_base_1.0.safetensors.part .comfyui/models/checkpoints/sd_xl_base_1.0.safetensors
mkdir -p storage/staging/comfy-output
.venv-comfy/bin/python .comfyui/main.py --listen 127.0.0.1 --port 8188 --output-directory "$PWD/storage/staging/comfy-output"
```

In another terminal, `curl -fsS http://127.0.0.1:8188/system_stats` should return ComfyUI system data. The local workflow adapter will submit and track the ten jobs. [ComfyUI API routes](https://docs.comfy.org/development/comfyui-server/comms_routes)

There has been no checkpoint download, ComfyUI launch, image generation, external account authorization or Drive folder creation so far.
