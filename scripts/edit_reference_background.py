"""Replace the backdrop of a supplied photo with a local ComfyUI composite."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import time
from uuid import uuid4

from PIL import Image, ImageChops, ImageCms, ImageFilter, ImageOps

from app.config import ROOT, Settings
from app.services.generation.adapter import ComfyUIAdapter


MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 8_000_000


def open_image(file: Path) -> Image.Image:
    if file.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"{file.name} exceeds 32 MiB")
    with Image.open(file) as image:
        if image.format not in {"JPEG", "PNG", "WEBP", "AVIF"}:
            raise ValueError(f"{file.name} must be a JPEG, PNG, WebP or AVIF image")
        if image.width * image.height > MAX_PIXELS or getattr(image, "is_animated", False):
            raise ValueError(f"{file.name} must be a still image of at most 8 megapixels")
        return ImageOps.exif_transpose(image)


def normalize_photo(image: Image.Image) -> Image.Image:
    profile = image.info.get("icc_profile")
    if profile:
        try:
            return ImageCms.profileToProfile(
                image.convert("RGB"), BytesIO(profile), ImageCms.createProfile("sRGB"), outputMode="RGB",
            )
        except (OSError, ImageCms.PyCMSError) as exc:
            raise ValueError("Could not convert the source color profile to sRGB") from exc
    return image.convert("RGB")


def mask_for(
    image: Image.Image, source: Path, mask_path: Path, custom: Path | None, tool: Path | None,
) -> tuple[Image.Image, str]:
    if custom:
        mask, method = open_image(custom).convert("L"), "provided"
    elif image.mode in {"RGBA", "LA", "P"} and image.convert("RGBA").getchannel("A").getextrema()[0] < 255:
        mask, method = image.convert("RGBA").getchannel("A"), "source_alpha"
    else:
        command = [str(tool)] if tool else ["swift", str(ROOT / "scripts/foreground_mask.swift")]
        result = subprocess.run(
            [*command, str(source), str(mask_path)],
            check=False, text=True, capture_output=True, timeout=90,
        )
        if result.returncode:
            raise RuntimeError(f"Foreground detection failed. Supply a mask with --mask. {result.stderr.strip()}")
        mask, method = open_image(mask_path).convert("L"), "macos_vision"
    if mask.size != image.size:
        raise ValueError("Foreground mask dimensions must match the oriented photo")
    if mask.getextrema()[0] > 16 or mask.getextrema()[1] < 240:
        raise ValueError("Foreground mask needs both a preserved subject and a replaceable background")
    histogram = mask.histogram()
    black, white = sum(histogram[:16]), sum(histogram[240:])
    if min(black, white) < mask.width * mask.height * 0.01:
        raise ValueError("Foreground or background coverage is too small. Review the mask.")
    return mask, method


def studio_background(mask: Image.Image, color: str, backdrop: Path | None = None) -> Image.Image:
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError("Use a hex background color such as #eee8df")
    size = mask.size
    if backdrop:
        background = ImageOps.fit(normalize_photo(open_image(backdrop)), size, Image.Resampling.LANCZOS)
    else:
        background = Image.new("RGB", size, color)
        falloff = Image.radial_gradient("L").resize(size, Image.Resampling.BILINEAR)
        background = Image.composite(
            Image.new("RGB", size, "#51483f"), background, falloff.point(lambda value: value // 14),
        )
    width, height = size
    offset = max(1, min(size) // 95)
    shadow = Image.new("L", size)
    shadow.paste(mask.crop((0, 0, width, height - offset)), (0, offset))
    shadow = shadow.filter(ImageFilter.GaussianBlur(max(1, min(size) // 43)))
    return Image.composite(Image.new("RGB", size, "#44362a"), background, shadow.point(lambda value: value // 5))


def composite(adapter: ComfyUIAdapter, prefix: str) -> tuple[dict, bytes]:
    workflow = json.loads((ROOT / "workflows/comfyui/reference_background_api.json").read_text())
    for node in ("1", "2", "3"):
        inputs = workflow[node]["inputs"]
        inputs["image"] = f"{prefix}/{inputs['image']}"
    workflow["5"]["inputs"]["filename_prefix"] = f"{prefix}/edited"
    request_id = str(uuid4())
    adapter.submit(workflow, request_id)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        result = adapter.result(request_id)
        if result is not None:
            if result.error or len(result.images) != 1:
                raise RuntimeError(result.error or "ComfyUI returned an unexpected number of photos")
            return workflow, adapter.retrieve(result.images[0])
        time.sleep(0.5)
    raise TimeoutError(f"ComfyUI is still working on request {request_id}")


def edit_photo(
    settings: Settings, photo: Path, custom_mask: Path | None, color: str, *, mask_tool: Path | None = None,
    backdrop: Path | None = None, namespace: str = "reference_edits",
) -> dict:
    original = open_image(photo)
    normalized = normalize_photo(original)
    adapter = ComfyUIAdapter(settings.comfyui_url)
    if adapter.queued_ids():
        raise RuntimeError("The local ComfyUI queue is busy")
    staging = settings.staging_path.resolve()
    current_bytes = sum(file.stat().st_size for file in staging.rglob("*") if file.is_file() and not file.is_symlink())
    reserved_bytes = original.width * original.height * 15
    if current_bytes + reserved_bytes > settings.temp_limit_mb * 1024 * 1024:
        raise ValueError("The managed staging directory has insufficient space for this edit")
    name = re.sub(r"[^a-z0-9]+", "_", photo.stem.casefold()).strip("_")[:60] or "photo"
    if not re.fullmatch(r"[a-z0-9_]+", namespace):
        raise ValueError("Invalid staging namespace")
    prefix = f"{namespace}/{name}_{uuid4().hex[:10]}"
    inputs = staging / "comfy-input" / prefix
    inputs.mkdir(parents=True, exist_ok=False)
    source = inputs / "source.png"
    mask_path = inputs / "foreground.png"
    normalized.save(source)
    mask, method = mask_for(original, source, mask_path, custom_mask, mask_tool)
    mask.save(mask_path)
    studio_background(mask, color, backdrop).save(inputs / "background.png")
    workflow, data = composite(adapter, prefix)
    output = staging / "comfy-output" / prefix
    with Image.open(BytesIO(data)) as edited:
        result = edited.convert("RGB")
    if result.size != normalized.size:
        raise ValueError("ComfyUI changed the original photo dimensions")
    opaque_foreground = mask.point(lambda value: 255 if value == 255 else 0)
    difference = ImageChops.difference(result, normalized)
    opaque_difference = Image.composite(difference, Image.new("RGB", result.size), opaque_foreground)
    if max(high for _, high in opaque_difference.getextrema()) > 1:
        raise ValueError("ComfyUI changed the fully masked foreground beyond PNG rounding")
    files = list(output.glob("edited_*.png"))
    if len(files) != 1 or sha256(files[0].read_bytes()).digest() != sha256(data).digest():
        raise ValueError("The staged image does not match the ComfyUI result")
    # SaveImage truncates float color channels. Restore exact 8-bit source values
    # on the opaque part of the matte, while keeping ComfyUI's feathered edges.
    exact = Image.composite(normalized, result, opaque_foreground)
    final = output / f"{name}_background.png"
    exact.save(final)
    details = {
        "status": "pending_review",
        "input_name": photo.name,
        "input_sha256": sha256(photo.read_bytes()).hexdigest(),
        "mask_method": method,
        "mask_path": str(mask_path),
        "background_color": None if backdrop else color,
        "backdrop_path": str(backdrop) if backdrop else None,
        "backdrop_sha256": sha256(backdrop.read_bytes()).hexdigest() if backdrop else None,
        "image_size": list(result.size),
        "output_path": str(final),
        "output_sha256": sha256(final.read_bytes()).hexdigest(),
        "opaque_foreground_pixel_count": mask.histogram()[255],
        "opaque_foreground_pixel_differences": 0,
        "workflow": workflow,
    }
    (output / "edit.json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    return details


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo", type=Path)
    parser.add_argument("--mask", type=Path, help="Grayscale image with food and plate in white")
    parser.add_argument("--background", default="#eee8df", help="Studio background color, default: warm stone")
    parser.add_argument("--backdrop", type=Path, help="Use a supplied backdrop image")
    args = parser.parse_args()
    try:
        details = edit_photo(Settings.load(), args.photo, args.mask, args.background, backdrop=args.backdrop)
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Farzii: {error}\n")
    print(json.dumps({key: value for key, value in details.items() if key != "workflow"}, indent=2))


if __name__ == "__main__":
    main()
