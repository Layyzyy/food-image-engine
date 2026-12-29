# Farzii restaurant menus and 4K dish photos

This Bengaluru snapshot contains 1,909 menu entries from 24 restaurants. The [photo index](menu_photo_index.csv) tracks 864 verified WebP photos across 22 restaurants, plus entries that still need suitable source photos. Each published image has a 3840 px longest side and preserves its original scene and aspect ratio. These images are processed source photographs.

- [Master menu with photo paths](menu.csv)
- [4K photo manifest and checksums](image_reference_manifest.csv)
- [Photo status for every menu entry](menu_photo_index.csv)
- [Restaurant-specific menus](menus/)
- [Dilli Da Dhaba menu and 111 verified photos](../dilli_da_dhaba_4k/)

Photo paths are relative to the repository root. The original extraction statuses, source URLs, and printed menu pages remain available. The browser manifests, raw photo maps, and unmapped-photo report document the extraction as it was captured. Their thumbnail paths refer to the [original dataset commit](https://github.com/Layyzyy/food-image-engine/tree/da374d417145da0081f54e0b7fe61c0e03df0bec/datasets/farzii_restaurants_20261229).

The generation queue records which dishes already have verified 4K assets. Entries without usable photographs have an empty photo path. Join the menu and photo index on the menu_row_id column.

For catalog integration, review availability, prices, serving details, and usage rights against the restaurant and source records.
