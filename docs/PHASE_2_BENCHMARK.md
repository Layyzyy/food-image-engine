# Phase 2 — SDXL local image generation benchmark

**Result on December 23, 2026.** All ten approved trial images were generated locally on the Apple M4 GPU. All passed the basic technical checks. The preliminary visual screening found several important regional-dish and presentation errors, so all ten remain pending human review.

The benchmark writes a contact sheet and the individual PNGs to local staging. The assets are produced on the machine running the benchmark.

## 1. Installed and verified configuration

| Item | Actual result |
| --- | --- |
| Model | SDXL 1.0 Base |
| Checkpoint | sd_xl_base_1.0.safetensors |
| Downloaded size | 6,938,078,334 bytes (6.94 GB) |
| SHA-256 | 31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b |
| Model repository revision | 3506b228e6ab1717a22b9501ce32a2e9ebbd9ad5 |
| Model licence | CreativeML Open RAIL++-M |
| Local inference server | ComfyUI v0.49.0 |
| ComfyUI commit | 81ede5430d11d1b4020e8bf0d84fbf990896696e |
| Runtime | Python 3.12.12, PyTorch 2.16.0, Apple MPS |
| Precision | Diffusion weights FP16, VAE bfloat16 (observed server logs) |
| Network | 127.0.0.1:8188, offline flag, custom nodes disabled |
| Resolution | 1024 × 1024 square |
| Sampling | DPM++ 2M, Karras scheduler, 20 steps, CFG 6.0 |
| Batch size | 1 |
| Seeds | 2026122301 through 2026122310 |
| Paid AI inference fees | ₹0 |

The checkpoint was downloaded from its pinned official repository, its published digest verified before installation, and its licence saved alongside the weights. Actual installed model provenance is recorded in the SQLite model registry. [SDXL checkpoint and digest](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/3506b228e6ab1717a22b9501ce32a2e9ebbd9ad5/sd_xl_base_1.0.safetensors) · [Licence](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/LICENSE.md)

## 2. Measured performance

| Metric | Actual result |
| --- | ---: |
| Trial requests / real output files | 10 / 10 |
| Generation success rate | 100% |
| Basic technical validation passed | 10 / 10 |
| Average ComfyUI execution time | 119.84 s |
| Median ComfyUI execution time | 118.43 s |
| Fastest / slowest | 104.15 s / 143.30 s |
| Total model execution time | 19 min 58 s |
| Wall time of recorded ten-case run | 20 min 18 s |
| Largest sampled ComfyUI process RSS | 1.89 GiB |
| Lowest sampled available system memory | 0.95 GiB |
| Observed swap usage during testing | Approximately 4.1 GiB at a late observation |
| Combined original PNG sizes | 17,337,065 bytes (17.34 MB) |
| Staging usage including preview | Approximately 17 MiB |
| Remaining disk space at post-run inspection | 76 GiB |
| Approved production images | 0 |
| Drive uploads | 0 |

ComfyUI reported MPS as the active device and loaded the FP16 diffusion model onto the GPU. Its first request logged approximately 4,897 MB of diffusion weights and 1,561 MB of text-encoder weights loaded. System-available memory and ComfyUI process resident memory were sampled every three seconds when available. Resident memory excludes portions of unified GPU allocations, and macOS may compress or swap pages during execution. A precise peak MPS allocator measurement inside ComfyUI was unavailable. Low available memory is a material constraint for concurrent generation, so continue with batch size one.

Elapsed times are measured by ComfyUI execution timestamps. They include model loading/offloading, sampling and image decoding, and exclude manual review and Drive synchronization. The total wall time is measured from the start and end of the persisted benchmark run.

## 3. Per-dish visual screening

This is a preliminary visual assessment by the assistant. It can flag visible deviations, but a human familiar with the authentic dishes must confirm ingredient identity, dietary suitability and presentation before approval.

| Dish | Time (s) | Visual screening | Observation |
| --- | ---: | --- | --- |
| Masala Dosa | 130.73 | Regeneration recommended | The folded crisp dosa and potato filling are absent. The result resembles stacked thin flatbreads. |
| Idli Sambar | 143.30 | Focused review | Idlis are recognizable, but multiple bowls, a rice-like side and extra legumes make the presentation distracting. |
| Paneer Butter Masala | 116.13 | Focused review | Orange gravy and paneer cubes are recognizable. Oversized basil-like leaves and scattered cheese distract and may be inaccurate. |
| Chicken Biryani | 120.72 | Promising candidate | The rice and visible chicken pieces are plausible. The props and spices can be simplified. |
| Pav Bhaji | 121.30 | Regeneration recommended | Pav is visible, but the gravy contains numerous distinct bean-like pieces and resembles a whole-legume curry instead of mashed bhaji. |
| Veg Hakka Noodles | 115.25 | Promising candidate | Noodles and julienned vegetables are recognizable; garnish is excessive but the core dish is plausible. |
| Ragi Mudde | 116.06 | Focused review | Dark millet balls are identifiable, but the surface is uniformly dry and grainy rather than the expected smooth cooked appearance. |
| Misal Pav | 122.00 | Regeneration recommended | Sprout/legume curry is visible, but the pav is missing and the topping is uncertain. |
| Gulab Jamun | 108.75 | Regeneration recommended | The sweets are excessively glossy with near-perfect reflective surfaces and little visible syrup. |
| Filter Coffee | 104.15 | Regeneration recommended | A handled metal mug with latte art misrepresents the intended traditional South Indian filter coffee presentation. |

Each PNG decoded at 1024 × 1024, with nonblank luminance and distinct SHA-256 hashes. Automated checks do not prove dish accuracy. Visual screening yields two promising candidates, three requiring focused review and five recommended for later regeneration. None has been automatically approved or marked rejected in the production registry.

The images share a warm neutral background and consistent square food-photography composition. The main quality issue is missing or incorrect dish-specific visual attributes, especially Indian regional presentation. The initial deterministic prompts need more precise, reviewed physical descriptions and dish-specific negative cues for subsequent trials. For example, masala dosa should visibly show a thin crisp crepe folded around potato masala, and misal pav must show the bread alongside the sprout curry.

## 4. Model decision

SDXL is technically feasible for Farzii's M4 and remains the working development image model. At this tested resolution and configuration, 10/10 requests ran successfully. The image fidelity results do not justify unreviewed mass generation. Final bulk-model selection should follow improved prompt validation and further explicitly approved trials, potentially comparing a second compatible model.

Based only on the measured initial mean of 119.84 seconds per image, 500 successful images would take approximately 16.6 hours of model execution and 1,000 approximately 33.3 hours. Retries, human review and Drive work would increase the total. Actual duration depends on the image configuration, background workload and memory pressure.

## 5. Implementation and persistence

- ComfyUI is launched in the isolated image environment with the offline flag and built-in nodes only. An image-generation adapter submits the local API workflow, uses a stable request ID, monitors history and retrieves the PNG through the local API.
- The benchmark script reads the fixed ten-food CSV and checks master image availability before submitting. It persists each request ID, food ID, seed, positive/negative prompt and full workflow in the benchmark manifest.
- Each response is hashed, compared with its owned on-disk output and subjected to basic technical validation. An image version and original asset record are committed to SQLite with pending-review and pending-upload status.
- The post-run database contains ten distinct image versions referencing ten different foods, ten original assets, and one registered verified checkpoint. SQLite integrity is OK, with zero foreign-key violations.
- Re-running the completed benchmark returned the existing ten results without another request. Each case retains exactly one attempt and there remain exactly ten original PNG files.
- A preliminary technical check and a report are included in Phase 2. Full persistent generation scheduling, review actions, WebP variants and Drive upload/verification/cleanup will be implemented in their planned phases.

The images remain temporarily staged in the managed ComfyUI output directory, consuming about 17 MiB of the configured 500 MB capacity. The designated Drive account has not completed OAuth authorization, so these files must remain recoverable until upload verification and registry persistence are implemented and performed. All images have the representative-image provenance notice and remain pending review.

## 6. Actual artifacts

- Contact sheet at `storage/staging/previews/sdxl_base_initial_10.jpg`.
- Benchmark manifest at `logs/sdxl_base_initial_10.json` with exact prompts, workflows, seeds, paths, timestamps, checksums, and individual measurements.
- Per-dish metrics CSV at `logs/sdxl_base_initial_10_metrics.csv`.
- Summary JSON at `logs/sdxl_base_initial_10_summary.json`.
- ComfyUI execution log at `logs/comfyui_phase2.log` if server output was redirected there.
- [Reusable SDXL workflow](../workflows/comfyui/sdxl_base_api.json)
- [Pinned local ComfyUI dependencies](../workflows/comfyui/requirements-v0.49.0-macos-arm64.txt)

The SQLite database is local and ignored by Git, along with the generated PNGs, model weights and logs. The source, workflow template, migrations and benchmark scripts are versionable.

## 7. Manual verification and next implementation phase

ComfyUI is available at [http://127.0.0.1:8188](http://127.0.0.1:8188). Its loaded model memory was released after the benchmark so other work can use the Mac's unified memory.

```sh
uv run farzii stats
uv run pytest -q
uv run alembic check
uv run python scripts/report_benchmark.py
curl -fsS http://127.0.0.1:8188/system_stats
```

To start the server after a restart, run `uv run python scripts/start_comfyui.py`. The benchmark script resumes its saved ten-case manifest and does not generate additional images when the run is complete.

Phase 3 will add the durable generalized background generation queue, bounded retries and request deduplication. Phase 4 will enable explicit human approval/rejection, technical duplicate checks and WebP image variants. Drive OAuth and permanent synchronization are Phase 5. The separate initial 500–1,000-image batch still requires explicit approval.
