# Farzii — restaurant menu and food reference dataset

Extraction snapshot: **29 December 2026**, Bengaluru. This dataset is intended for the restaurant catalog and food-image-generation workflow, not as an assertion of live restaurant prices or actual dish appearance.

## Inventory

- 24 distinct restaurants; 1,909 menu entries (1,716 online-order rows and 193 printed-menu rows).
- 813 menu entries linked to 800 distinct, SHA-256-verified individual reference files (790 from the latest batch plus 10 from Sri Krishna Nanda Gokul).
- All 820 captured individual source files included; 20 additional capture variants are not mapped to a dish in the master and are listed separately.
- 12 original printed-menu page images; 87 of the printed-menu rows have embedded photos, not standalone references.
- All 82 rows of the alternate Wok On Roll price list are included separately and not counted twice.
- 27 listed online-source photos could not be downloaded; their URLs are retained. 876 online menu items have no listed individual photo. Other printed-menu items may have no embedded photo.

## Files for the image-generation team

| File | Purpose |
|---|---|
| `menu.csv` | One master row per menu entry, including name, category, price, dietary label, source and photo status. |
| `image_reference_manifest.csv` | 813 rows with verified local source thumbnails and SHA-256 hashes. |
| `image_generation_queue.csv` | All 1,909 rows, including those without a standalone reference; separates source-photo status from menu provenance. |
| `dataset_summary.json` | Overall counts. |
| `menus/` | Individual restaurant CSV exports. |
| `restaurant_menus/` | Original source photographs, printed menu pages and per-restaurant photo maps. |
| `reports/` | Source inventories, latest-batch status, unresolved photos, printed-menu transcription and alternate prices. |

All `local_photo_path`, `local_menu_page_path`, `local_page_path` and manifest asset paths are relative to the repository root, so teammates can use them immediately after cloning. Reference file extensions reflect the actual bytes (AVIF, JPEG, WebP or PNG). The source captures are small original thumbnails, often 130 × 130; they are **not** 4K assets yet. Multiple menu rows can share a source image. Use the row ID for dish mappings and the SHA-256 for deduplicating reference assets. Review references before generating or assigning an image, and label generated images appropriately.

## Import preview

With the upstream engine's dependencies installed, initialize its local catalog as documented in the repository README, then run:

```bash
uv run farzii import-csv datasets/farzii_restaurants_20261229/menu.csv --preview
```

The upstream importer recognizes the `food_name` column and normalizes names; it does not automatically import all restaurant attributes or generate 4K images. The queue provides source references for the remaining workflow.

## Review before publication

Grill House offered only a five-item sample menu, not a verified complete order menu. Wok On Roll had two conflicting printed price lists; the delivery-labelled version is in the master and the alternate price list remains in the reports. Some printed dietary labels are not stated; a row with a conflicting dish name and menu column is specifically marked for review. D Rooftop Dhaba's individual photos are embedded in menu pages; they have not been cropped or presented as separate source photos. Descriptions may be partial. Prices and actual availability must be confirmed with the restaurant, and commercial publication rights and source-image fidelity must be checked before using the assets in a live app.

No database, environment file, credentials, caches, checkpoints, or generated 4K images are included.
