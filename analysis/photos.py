"""Cuts the products out of the photos in US recall notices, for the shelves on the web page."""

import hashlib
import io
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from PIL import Image, ImageChops, ImageDraw, ImageFilter

LARGEST = 360
#: How far a colour may be from the backdrop, summed over the three channels, and still be backdrop.
TOLERANCE = 42
MARK = (255, 0, 255)


def cut_out(photo: Image.Image) -> tuple[Image.Image, bool]:
    """The product without its white backdrop, and whether there was a white backdrop to remove."""
    photo = photo.convert("RGBA")
    backed = Image.new("RGBA", photo.size, "white")
    backed.alpha_composite(photo)
    image = backed.convert("RGB")
    image.thumbnail((LARGEST * 2, LARGEST * 2))
    # A white rim joins up all the backdrop that touches an edge, so one fill reaches it.
    framed = Image.new("RGB", (image.width + 2, image.height + 2), "white")
    framed.paste(image, (1, 1))
    filled = framed.copy()
    ImageDraw.floodfill(filled, (0, 0), MARK, thresh=TOLERANCE)
    difference = ImageChops.difference(filled, Image.new("RGB", filled.size, MARK)).convert("L")
    # Backdrop seen through a gap in the product, such as under a handle, is pure white and flat.
    holes = ImageChops.darker(*framed.split()[:2]).point(lambda v: 255 if v >= 254 else 0)
    holes = ImageChops.darker(holes, framed.getchannel(2).point(lambda v: 255 if v >= 254 else 0))
    holes = holes.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MaxFilter(9))
    mask = difference.point(lambda v: 255 if v else 0)
    outer = mask.crop((1, 1, image.width + 1, image.height + 1))
    mask = ImageChops.subtract(mask, holes).crop((1, 1, image.width + 1, image.height + 1))
    width, height = mask.size
    edge = [outer.getpixel((x, y)) for x in range(width) for y in (0, height - 1)]
    edge += [outer.getpixel((x, y)) for y in range(height) for x in (0, width - 1)]
    is_clean = edge.count(0) / len(edge) > 0.8
    if is_clean:
        # Opening removes specks and thin leftovers; the blur softens the cut.
        mask = mask.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
        image.putalpha(mask)
        box = mask.point(lambda v: 255 if v > 40 else 0).getbbox()
        if box:
            image = image.crop(box)
    image.thumbnail((LARGEST, LARGEST))
    return image, is_clean


def vividness(image: Image.Image) -> float:
    """How colourful the product is, from 0 to 1, leaving out the removed backdrop."""
    small = image.convert("RGBA").resize((40, 40))
    pixels = [(max(p[:3]) - min(p[:3])) / 255 for p in small.get_flattened_data() if p[3] > 128]
    return round(sum(pixels) / len(pixels), 3) if pixels else 0.0


def prepare(url: str, folder: Path, client: httpx.Client) -> dict | None:
    """Download and cut one photo, or reuse the one already in the folder."""
    name = hashlib.sha256(url.encode()).hexdigest()[:16]
    done = [folder / f"{name}-{kind}.webp" for kind in ("cut", "photo")]
    path = next((p for p in done if p.exists()), None)
    if path is None:
        try:
            answer = client.get(url)
            answer.raise_for_status()
            image, is_clean = cut_out(Image.open(io.BytesIO(answer.content)))
        except (httpx.HTTPError, OSError, ValueError):
            return None
        path = done[0 if is_clean else 1]
        image.save(path, "WEBP", quality=78, method=5)
    with Image.open(path) as image:
        shape = {"file": path.name, "w": image.width, "h": image.height, "cut": path.stem.endswith("cut")}
        return shape | {"vivid": vividness(image)}


def prepare_all(urls: Iterable[str], folder: Path) -> dict[str, dict]:
    folder.mkdir(parents=True, exist_ok=True)
    urls = list(urls)
    wanted = {hashlib.sha256(url.encode()).hexdigest()[:16] for url in urls}
    for old in folder.glob("*.webp"):
        if old.name.partition("-")[0] not in wanted:
            old.unlink()
    with (
        httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": "open-gov-data-layer"}) as client,
        ThreadPoolExecutor(6) as pool,
    ):
        results = list(pool.map(lambda url: prepare(url, folder, client), urls))
    return {url: result for url, result in zip(urls, results, strict=True) if result}
