# Learning Farzii's engineering decisions

This guide covers the environment and catalog phases completed so far. Subsequent phases will add their own implementation and interview notes.

## Phase 0 — Environment, local models and inference feasibility

1. **What we are building.** A reproducible local AI inference environment and an evidence-based plan for image generation and menu search.
2. **Why.** The Mac has finite memory, so selecting a model that fits matters as much as image quality. Running inference locally removes per-request AI service costs.
3. **How it works.** A PyTorch tensor is a multidimensional array. Metal/MPS executes supported tensor operations on the Apple GPU. A diffusion model repeatedly transforms a noisy representation into an image based on prompt conditioning. Ollama separately serves text models and embeddings. Embeddings are numerical representations useful for comparing the meaning of menu names.
4. **Why these technologies.** PyTorch has a native MPS backend and ComfyUI provides reusable graph-based workflows over a local API. Existing Ollama models can serve embeddings without adding another inference stack.
5. **Alternatives.** MLX or stable-diffusion.cpp could provide Apple-specific or smaller-runtime alternatives. Diffusers in a custom Python process provides more programmatic control. SD 1.5 consumes less memory than SDXL. FLUX quantization trades precision for memory.
6. **If we skip this component.** A model download may consume many GB yet be unusable. Unsupported operators, memory pressure or excessively slow inference could derail bulk generation.
7. **Limitations.** A working tensor calculation only proves MPS execution. It cannot establish diffusion performance or food authenticity. Benchmarking ten real dishes is required before a default model is chosen.
8. **Production.** Keep image inference asynchronous behind a model adapter. Workers can be added or upgraded independently, while the backend continues serving approved images.
9. **Interview questions.** How does unified memory differ from discrete GPU VRAM? Why does fp16 reduce memory consumption? How does a diffusion model differ from an embedding model? What measurements determine whether a model is feasible?
10. **Interview explanation.** “I inspected hardware and package compatibility, ran a real MPS operation, measured embedding API response, and selected a candidate checkpoint based on memory, licensing and image requirements. I designed a bounded representative benchmark before committing to the model.”

## Phase 1 — Master dataset, normalization and persistence

1. **What we are building.** A normalized master food catalog, aliases, image version and asset records, repeatable database migrations, and a name-only CSV preview/import.
2. **Why.** Multiple restaurants can use different names for one dish. A stable master food ID avoids making multiple copies of the same image and protects relationships across menu imports.
3. **How it works.** Normalization turns names into comparison keys, preserving dietary and preparation words. A known alias resolves to the canonical record. Unknown names become provisional entries needing review. SQLAlchemy maps Python classes to SQLite rows. A transaction serializes catalog writes and unique constraints prevent duplicate keys. Drive assets have independent file IDs and verification timestamps. Import provenance preserves the raw input.
4. **Why SQLite, SQLAlchemy and Alembic.** SQLite is fast for a single-machine workload and needs no database server. SQLAlchemy provides explicit ORM relationships and SQL queries. Alembic applies versioned schema changes so existing data survives application updates.
5. **Alternatives.** A CSV-only implementation is simpler for a one-off experiment but cannot maintain reliable relationships or concurrent writes. PostgreSQL provides stronger multi-user concurrency at production scale. A dedicated search engine can index larger catalogs when warranted.
6. **If we skip this component.** Repeated imports or concurrent restaurant onboarding could generate duplicates. Renaming a dish would break filename-based links. Review, provenance and recovery become difficult without stable records.
7. **Limitations.** The starter recipes are handcrafted, typical dish metadata. They require review for real restaurants. Current name matching uses canonical keys and curated aliases; fuzzy and semantic matching, ingredient checks against actual menus and the generation worker are later phases.
8. **Production.** Menu items and shared image IDs will have indexed relationships. The registry keeps one active approved master image per food, records immutable versions and synchronizes file references. A separate asynchronous worker claims jobs transactionally.
9. **Interview questions.** What are primary and foreign keys? Why use a unique index and a transaction together? Why should two versions of an image have different asset records? How does a database migration differ from creating all tables on every startup? Why are uncertain aliases unsafe?
10. **Interview explanation.** “I modeled a master food registry with stable identifiers and aliases. I used transactional, idempotent imports to prevent race-driven duplicates. Image versions and file variants have separate records, with constraints requiring verified metadata before a Drive asset can be treated as available. Ambiguous names preserve their original value and require a human decision.”

## Try the foundation

```sh
uv run farzii stats
uv run farzii import-csv datasets/example_menu.csv --preview
```

Notice that Masala Dose, Masala Dosa and Masala Dosa (1 Pc) share one canonical ID. Chicken Biryani and Veg Biryani remain distinct. SPL IDLI and Special Masala Dosa require review. The example illustrates why normalization must preserve meaningful food information and why an exact alias is stronger evidence than visual resemblance of names.

## Phase 2 — Local text-to-image inference

1. **What we are building.** A local ComfyUI inference service, a reusable SDXL workflow and an initial ten-dish benchmark. Images are registered with visible provenance and remain pending human review.
2. **Why.** Existing Ollama text models and embeddings cannot render food photographs. A dedicated image model provides a practical way to build the Farzii library once and reuse the results.
3. **How it works.** The checkpoint loader creates the model, text encoder and variational autoencoder. The text encoder turns positive and negative prompts into conditioning vectors. An empty latent image and seeded random noise enter a sampler. The sampler performs a fixed number of denoising steps under the text conditioning. The VAE decodes the finished latent into ordinary pixels. SaveImage writes the resulting PNG. Farzii calls the local API, retrieves the PNG and records the workflow, seed, checksum, timing and status in SQLite and its benchmark manifest.
4. **Why these technologies.** ComfyUI makes the entire computation graph inspectable, and PyTorch uses Apple's MPS backend for GPU inference. A simple HTTP adapter keeps the model execution independent of the catalog and database. SDXL has a mature high-resolution workflow and a commercially compatible model licence subject to its terms.
5. **Alternatives.** SD 1.5 trades resolution and detail for lower resource demand. FLUX variants have different architecture and memory requirements. MLX and stable-diffusion.cpp are alternative local inference backends; the application can implement the same generation interface for a different backend.
6. **If we skip this component.** Farzii would have to rely on externally sourced photos or unverified image services. Without saving exact workflow and seed information, it would also be hard to reproduce and diagnose incorrect outputs.
7. **Limitations.** Diffusion is probabilistic and can confuse ingredients and regional dishes. A seed aids reproducibility when the model and software configuration remain stable, but results can change across hardware or software versions. Technical image validation cannot verify dietary authenticity. The benchmark's sampled process RSS and available system memory are approximate resource observations rather than exact GPU allocation measurements.
8. **Production.** A durable asynchronous worker will claim missing-image jobs and submit them to a selected local model adapter. Image validation, WebP conversion, review and Drive upload run as separate recoverable operations. Earlier approved versions stay available while candidates are created.
9. **Interview questions.** What is latent diffusion? What is the role of the text encoder and VAE? What do sampling steps, seed and classifier-free guidance control? Why isolate image generation behind an asynchronous API? Why should a model checkpoint be verified by SHA-256?
10. **Interview explanation.** “I integrated a self-hosted ComfyUI server with an Apple MPS GPU and a reusable SDXL API workflow. Each generation uses curated food facts and a fixed configuration. The adapter returns real image data, which I hash, technically validate and register as pending review. Persistent request IDs and workflow records protect against duplicate submissions and support recovery.”
