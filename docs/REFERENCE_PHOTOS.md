# Reference photo edits and fallback drafts

Dilli Da Dhaba's [Zomato menu](https://www.zomato.com/bangalore/dilli-da-dhaba-kengeri-bangalore/order) exposed 278 orderable menu cards across 12 categories at inspection on December 28, 2026. The full menu CSV records dish names, menu dietary labels, prices and whether the card had a photo. Instant Data Scraper opened in Comet and produced partial tables. The browser's rendered menu and asset inventory supplied the complete card and image mappings.

Farzii confirmed permission to download, edit and reuse the source photos. All 111 linked images were retrieved from the menu page at its observed 130 × 130 size. Original sources and the exact mapping are preserved locally. Closely cropped food and serving ware cannot be recovered from a thumbnail. High-resolution originals, if available, can use the same process.

## Reference photos

The food, serving ware and any related components selected by a foreground mask are copied onto a new backdrop. ComfyUI composites the mask at the original resolution. Once the image is decoded into sRGB, fully opaque mask pixels are restored exactly after PNG rounding. Feathered mask edges blend into the backdrop. Review the cutout for a lost plate rim, ingredient, or side; pixel fidelity alone cannot identify an incomplete mask.

The two styled sets use locally rendered stone surfaces, mild side lighting and restrained spice or herb props at the edges. The dish occupies the center and retains its original scale. Selected plate and combo masks were manually corrected after visual inspection. Style references informed the layout. [Nikon food styling guide](https://www.nikon.ee/en_EE/learn-and-explore/magazine/tips-and-tricks/food-photography-with-donna-crous) · [Adobe Lightroom Academy](https://lightroom.adobe.com/academy/genres/food/presentation-and-styling)

## Fallback drafts

The fallback queue accepts only rows marked absent in the photographed menu inventory. It consults the registry before each submission and avoids creating another compatible asset. SDXL runs locally with 640 × 640 canvases, 14 sampling steps, batch size one and a stable seed for each menu item. The styled setting adds textured surfaces and edge props while keeping the dish central. Outputs are representative AI drafts awaiting review. A generic draft does not verify the restaurant's recipe or portion.

The run manifest records workflow, state and image provenance. Restarting with the same CSV and settings resumes the outstanding request and skips finalized cases. A busy queue, low staging capacity or ambiguous request state is surfaced in the log. The fixed initial benchmark remains a separate run.

## Local artifacts

- Menu inventory at `storage/dilli_da_dhaba_menu.csv`.
- Status CSV and before-and-after sheets under `storage/staging/previews/dilli_da_dhaba_menu/`.
- Authorized originals and edit manifests under `storage/staging/restaurant_photos/dilli_da_dhaba_menu/`.
- Styled references under `storage/staging/comfy-output/styled_menu_photos/`.
- Draft outputs under `storage/staging/comfy-output/dilli_da_dhaba_menu_generated/`.
- Generation progress log at `logs/dilli_da_dhaba_menu_generation.log` if run with output redirected there.

These paths describe files created by the original local run. Supply your own authorized photos and menu data in a fresh checkout. A photo can only become a production asset after review.

## Run locally

```sh
uv run python scripts/start_comfyui.py
# In a separate terminal, when the service is idle.
uv run python scripts/edit_reference_background.py path/to/photo.jpg --backdrop path/to/background.jpg
```

Use `--mask path/to/foreground.png` for a reviewed mask at the source resolution. White pixels retain the original image, black pixels show the backdrop, and gray pixels feather the transition.

For an existing restaurant batch, provide the same local menu CSV to resume it. The fallback CSV needs `food_name`, `category`, `dietary_label` (`veg`, `egg` or `non-veg`), and `photo_indicator` (`present` or `absent`) columns.

```sh
caffeinate -i uv run python -u scripts/generate_missing_menu_photos.py storage/your_menu.csv --styled
uv run python scripts/report_menu_assets.py storage/your_menu.csv
```
