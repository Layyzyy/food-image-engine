# Farzii architecture

The system has two independently runnable pipelines. Restaurant onboarding looks up the master registry immediately. Slow generation and synchronization operations run through durable jobs on the Mac.

```mermaid
flowchart TD
    A[CSV, Excel, Sheets, manual input] --> B[Import and normalize names]
    B --> C[Single master food registry]
    C --> D{Compatible approved image?}
    D -->|Yes| E[Reuse existing image ID]
    D -->|Uncertain dish| R[Manual identity review]
    D -->|Missing, verified identity| Q[Persistent generation queue]
    Q --> P[Deterministic prompt]
    P --> G[ComfyUI local GPU worker]
    G --> T[Managed temporary staging]
    T --> V[Technical validation and WebP conversion]
    V --> U[Drive upload and verification]
    U --> DB[Commit Drive file IDs and checksums to SQLite]
    DB --> CL[Clean owned temporary copies]
    DB --> H[Human authenticity review via private previews]
    H -->|Approved| C
    H -->|Manual regeneration| Q
    H -->|Rejected| REJ[Rejected version retained in Drive]
    M[Restaurant menu with original item names and details] --> N[Exact, alias, fuzzy and semantic matching]
    C --> N
    N -->|Safe, image available| E
    N -->|Ambiguous| R
    N -->|Missing approved image| D
    N -->|Restaurant photo| X[Restaurant-specific image]
    E --> F[Farzii backend response]
    X --> F
    R --> F
    DB --> BK[Consistent versioned database backups]
    BK --> DR[Private Drive database backups]
```

A rejected image is never a request to regenerate automatically. The diagram's regeneration path requires an explicit reviewer action. When uploads fail, retain files and retry through the sync worker before cleanup. Queue eligibility is checked independently of onboarding.

## 1. Application layers and phase boundaries

| Layer | Design |
| --- | --- |
| `app/services/normalization` | Unicode-aware conservative normalization; use stored aliases as evidence |
| `app/services/catalog` | Canonical food IDs, metadata and identity index |
| `app/services/imports` | Parse imports, validate, capture source names, preview and deduplicate |
| Database and migrations | SQLAlchemy, Alembic and SQLite WAL, foreign keys and unique indexes |
| Generation services and worker | Phase 2 implements a reusable local ComfyUI adapter, fixed ten-case benchmark and persisted provenance. Generalized queue and job/attempt records are Phase 3. |
| Prompt generator | Phase 2 implements deterministic food facts and photography templates. Broader configurable prompt management and optional bounded local LLM enrichment are planned. |
| Validation and optimization (planned) | Pillow decode, dimensions, luminance, hashes and WebP variants |
| Storage worker (planned) | Drive OAuth, resumable upload, verification, cleanup, bounded preview cache and backup |
| Matching services (planned) | Rule-based compatibility and candidate search with RapidFuzz and local embeddings |
| API and dashboard (planned) | FastAPI plus Streamlit; clients call business logic through the API |

The current CLI entry point works with real SQLite records. It provides preview, seed, import and statistics, and does not pretend to run the later services.

## 2. Generate once and reuse many

- Preserve a stable UUID per canonical food identity. Treat aliases as known mappings. Maintain the original text for every imported row or restaurant item.
- Check a live registry entry before queuing generation. A usable image is an approved, active master version with a verified compatible app asset (or an existing persisted file in explicit local-only mode).
- If a master image exists but lacks final review or storage verification, route it to the appropriate outstanding operation. Do not submit a redundant generation job.
- At job submission in Phase 3, take a write transaction, re-check the registry, and enforce a unique active-job key for food ID and requested image profile. Repeated imports and concurrent restaurant onboarding should converge on the same job.
- Generation mode will allow matching only, generating missing items, or explicitly regenerating selected items. Preview has zero generation side effects.
- Store every version. Replacing an image is an explicit review operation that activates the new verified approved version and retires the old version in one transaction. The old remote assets remain recoverable.
- Usage counts will be computed from indexed image mappings to actual menu items, so changing a mapping updates counts without copying image bytes.
- Restaurant-provided images with lawful provenance have priority for that specific restaurant. A generic master photo includes the customer-facing notice "Representative image. Actual dish may vary."

The current name-only preview implements exact canonical and declared alias identification, lookup of usable image registry records, and counts of unique entries, duplicates, missing and unresolved food identities. A missing safe image is not by itself authorization to generate. The generation queue is a later phase.

## 3. Drive-first permanent storage

Permanent assets live in the intended account's private Google Drive repository, using the explicitly configured expected email in the ignored local `.env`. During OAuth setup, use the official Drive API desktop flow, verify `about.get` returns the expected email, and require explicit authorization for the account.

Use scope `https://www.googleapis.com/auth/drive.file`. It gives application-specific file access. For an externally created root folder, the owner must grant the app access through a compatible picker or create the root with the app. [Official scope guidance](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

The root folder and its children are created once and their IDs tracked in application settings.

```text
Farzii_AI_Food_Image_Engine/
├── 01_Master_Food_Library/
├── 02_Original_High_Resolution/
├── 03_Optimized_App_Images/
├── 04_Thumbnails/
├── 05_Pending_Review/
├── 06_Rejected_Images/
├── 07_Food_Metadata/
├── 08_Database_Backups/
└── 09_Generation_Reports/
```

Use cuisine and stable food/version subfolders for image-bearing branches. The twelve category names are South_Indian, North_Indian, Maharashtrian, Chinese, Biryani_and_Rice, Fast_Food, Street_Food, Beverages, Desserts, Bakery, Continental and Other_Regional. Map the starter dataset's Indo-Chinese category to Chinese for storage. Example name `masala_dosa.webp` within the relevant food/version folder, with the food and asset UUIDs held in app properties. Drive allows duplicate names so folder/asset IDs and checksums are authoritative.

### Planned upload sequence

1. The worker uses a managed staging path and a unique job output prefix for ComfyUI, records the original image and validates it.
2. It produces the original, master WebP, 512-pixel app edition and 256-pixel thumbnail with dimensions and hashes.
3. It records durable pending asset and upload-job entries. Reserve a Drive file ID before the upload and persist it. Use app properties for asset ID, image ID, variant and content hash.
4. Upload each private pending-review asset. Use resumable upload where useful. On timeout, lookup the reserved file ID; retry with bounded exponential backoff and jitter. Google's API allows pre-generated IDs for binary assets, preventing duplicate remote files across ambiguous upload responses. [Drive upload guide](https://developers.google.com/workspace/drive/api/guides/manage-uploads)
5. Retrieve remote metadata using the file ID, verify byte count and the available binary checksums (compare MD5 where supported, and SHA-256 when returned). Store SHA-256 locally. For a missing checksum, retrieve and hash the file before marking verified. [Drive file fields](https://developers.google.com/workspace/drive/api/reference/rest/v3/files)
6. Commit verified IDs, folder IDs, URL, size and checksum in SQLite in one durable transaction. Cleanup is a resumable operation after that commit. It must only remove job-owned paths under configured staging and owned ComfyUI outputs.
7. Review via authenticated download or a size-bounded temporary cache. On approval, move the verified remote assets into the four permanent category/version branches using their existing Drive file IDs. Record completed moves, then activate the approved image transactionally. On rejection, move to the rejected branch and apply a configured retention policy.
8. Recover interrupted upload or cleanup jobs by inspecting the persisted state and reserved remote ID after restart. Keep staged files when upload verification fails. Never remove unrelated files or model weights.

Drive is the permanent master repository including originals, pending and rejected images, versions and backups. The local default is only staging, the application DB and its dependencies. Explicit local-only development mode will retain local assets within the configured staging limit until Drive migration or manual export; upcoming generation must pause when that mode fills.

The 500 MB cap includes staged originals, variants, ComfyUI-owned output copies and preview cache. Before reserving a job, account for existing files and conservative expected output size. Keep failed uploads. Evict only re-fetchable preview cache and verified-and-committed image copies. Pause and resume the worker when capacity changes.

### Backups and delivery

Use `sqlite3.Connection.backup()` to snapshot the active database into a separate staging file. Verify it with integrity checks, upload it to a versioned backup folder, confirm size/checksum, and persist backup status. Stage a restore into a new empty directory, download the selected backup, verify its checksum and run SQLite integrity and schema checks before switching the configured database. Reconcile existing Drive asset IDs rather than re-uploading everything.

Use `about.get(fields="user(emailAddress),storageQuota(limit,usage,usageInDrive,usageInDriveTrash)")` for account/quota information after OAuth and sum verified asset sizes for the Farzii library. Track last sync and backup times and failures. Store tokens in macOS Keychain or a permission-restricted ignored local credential directory. The Drive API remains on Standard Tier, with throttling and backoff when needed.

Dashboard previews use authenticated downloads. Production integration has a separate delivery interface mapping approved image IDs and variants to references in Farzii's backend or future storage when explicitly configured. The private Drive view URL is useful for administrators, while the future delivery adapter serves app images at appropriate traffic scale.

## 4. Relational data design

```mermaid
erDiagram
    FOODS ||--o{ FOOD_ALIASES : has
    FOODS ||--o{ FOOD_IMAGES : versions
    FOOD_IMAGES ||--o{ IMAGE_ASSETS : renditions
    FOOD_IMPORTS ||--o{ FOOD_IMPORT_ROWS : captures
    FOODS ||--o{ FOOD_IMPORT_ROWS : resolves
    FOODS ||--o{ GENERATION_JOBS : requests
    GENERATION_JOBS ||--o{ GENERATION_ATTEMPTS : records
    MODEL_REGISTRY ||--o{ GENERATION_JOBS : configures
    RESTAURANTS ||--o{ RESTAURANT_MENU_ITEMS : lists
    RESTAURANT_MENU_ITEMS ||--o{ IMAGE_MAPPINGS : receives
    FOOD_IMAGES ||--o{ IMAGE_MAPPINGS : reuses
    RESTAURANT_MENU_ITEMS ||--o{ REVIEW_QUEUE : flags
    IMAGE_ASSETS ||--o{ STORAGE_SYNC_JOBS : synchronizes
    FOODS ||--o{ FOOD_EMBEDDINGS : indexes
```

| Table | Phase | Purpose / important constraints |
| --- | --- | --- |
| foods | 1 implemented | Stable food ID, name key unique, source, review state, cuisine, dietary type, ingredients and preparation |
| food_aliases | 1 implemented | Alias key unique, foreign key to food, conflict checking in catalog service |
| food_imports, food_import_rows | 1 implemented | Source filename, row count, original/normalized names, matched food, duplicate and review flags |
| food_images | 1 implemented | Unique food/version; only one active approved version per food; provenance, seed, workflow and review fields |
| image_assets | 1 implemented | Unique image/variant and remote file ID, checksum/size, upload and verification status |
| generation_jobs, generation_attempts | 3 planned | Idempotency key, state, worker lease, attempts, timestamps, errors and retries |
| model_registry | 2 implemented | Verified checkpoint version, licence, source, model hash, file size and local engine revision; benchmark result stored in the run manifest |
| storage_sync_jobs | 5 planned | Asset references, reserved remote ID, attempts, verified timestamps, cleanup state |
| application_settings | 3/5 planned | Pause state, thresholds, configured roots, backup settings and quota policies |
| restaurants, restaurant_menu_items | 6 planned | Stable restaurant identity, original and normalized names, description, diet, portion, photo provenance |
| image_mappings | 6 planned | Selected food and image, confidence, method, compatibility evidence and mapping history |
| review_queue | 6 planned | Uncertain matches, missing data, decision reasons and resolved review |
| food_embeddings | 6 planned | Food ID, input fingerprint, model version/dimension and normalized embedding |

All IDs are stable. A food image has several assets because original, master, app and thumbnail have independent file IDs and storage states. SQLite WAL and foreign keys are enabled for each connection. The application serializes Phase 1 write transactions to prevent races across concurrent imports. Future PostgreSQL migration can use the same SQLAlchemy models with a PostgreSQL-specific worker concurrency strategy and revised database migrations.

## 5. Matching policy and test design

Normalize with conservative Unicode-aware token handling, preserving meaningful diet, ingredients, preparation and regional variants. Look for exact canonical names and curated aliases. Query RapidFuzz candidates and cached semantic vectors only if earlier stages are insufficient. Use local Ollama `mxbai-embed-large` with version-aware caching. Optional local LLM confirmation may choose from known IDs and reject uncertain matches.

Hard dietary, preparation, protein, origin and material portion incompatibilities take precedence over similarity scores. A fuzzy score or cosine similarity is evidence for a candidate and needs calibration against labelled cases to become a reliable automatic-match threshold.

The initial [matching cases](../datasets/matching_cases.csv) are handcrafted development examples, including both known identity variants and expected review. They are not restaurant-verified ground truth. Separate calibration and validation examples before establishing thresholds. In production use feedback from reviewed real menu items to measure precision (correct automatic matches / all automatic matches), recall (correct automatic matches / all safely matchable items), incorrect-match rate, unmatched rate and dietary mismatch rate. Candidate retrieval and approval are independent.

## 6. Benchmark protocol

After model-download approval, generate exactly the ten names in [benchmark_foods.csv](../datasets/benchmark_foods.csv) with one chosen candidate configuration. Record model source, SHA-256, workflow, prompt, negative prompt, seed, image dimensions, start/finish timestamps, generation duration, peak memory when measurable and failures. Sample process resident memory, system pressure and Metal allocation where accessible; process RSS alone is not the unified GPU peak.

Review each result on dish identity, ingredient correctness, diet, traditional presentation, photorealism, absence of visible text/watermark and composition. Track technical success rate separately from human approval rate. Choose a bulk model and resolution only once the trial establishes suitable quality and repeatable performance. Additional test images or alternative downloads require user authorization.

The current generation success rate, memory peak, average duration, and model quality score are unavailable until these real runs.
