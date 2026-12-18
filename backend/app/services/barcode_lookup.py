import logging
import os
import re
import unicodedata
import uuid
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", "/app/media"))
PRODUCTS_MEDIA_DIR = MEDIA_ROOT / "products"
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
LOOKUP_TIMEOUT = 4.0
IMAGE_DOWNLOAD_TIMEOUT = 8.0
USER_AGENT = "ShoppingListApp/1.0 (+https://github.com/enssilva/shopping-list)"

OPEN_DATABASES = [
    ("Open Food Facts", "https://world.openfoodfacts.org"),
    ("Open Beauty Facts", "https://world.openbeautyfacts.org"),
    ("Open Products Facts", "https://world.openproductsfacts.org"),
    ("Open Pet Food Facts", "https://world.openpetfoodfacts.org"),
]

LOOKUP_FIELDS = (
    "product_name,product_name_pt,brands,quantity,"
    "image_front_url,image_front_small_url,image_url"
)

ALLOWED_IMAGE_HOST_SUFFIXES = (
    "openfoodfacts.org",
    "openfoodfacts.net",
    "openbeautyfacts.org",
    "openproductsfacts.org",
    "openpetfoodfacts.org",
)


def _normalize_for_compare(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped).strip().lower()


def build_suggested_name(
    brand: Optional[str],
    product_name: Optional[str],
    quantity: Optional[str],
) -> str:
    primary_brand = brand.split(",")[0].strip() if brand else ""
    name = (product_name or "").strip()
    qty = (quantity or "").strip()

    parts = []
    if primary_brand:
        if not name or _normalize_for_compare(primary_brand) not in _normalize_for_compare(name):
            parts.append(primary_brand)

    if name:
        parts.append(name)

    result = " ".join(parts).strip()

    if qty:
        norm_qty = _normalize_for_compare(qty).replace(" ", "")
        norm_result = _normalize_for_compare(result).replace(" ", "")
        if not norm_qty or norm_qty not in norm_result:
            result = f"{result} {qty}".strip()

    return result


def lookup_product_by_barcode(barcode: str) -> dict:
    clean_barcode = (barcode or "").strip()
    if not clean_barcode or not clean_barcode.isdigit():
        return {"found": False, "barcode": clean_barcode}

    headers = {"User-Agent": USER_AGENT}
    params = {"fields": LOOKUP_FIELDS}

    for source_name, base_url in OPEN_DATABASES:
        url = f"{base_url}/api/v2/product/{clean_barcode}.json"
        try:
            response = requests.get(
                url,
                params=params,
                headers=headers,
                timeout=LOOKUP_TIMEOUT,
            )
            if response.status_code != 200:
                continue

            payload = response.json()
            if payload.get("status") != 1:
                continue

            product = payload.get("product") or {}
            product_name = (
                product.get("product_name_pt") or product.get("product_name") or ""
            ).strip() or None
            raw_brands = (product.get("brands") or "").strip()
            brand = raw_brands.split(",")[0].strip() if raw_brands else None
            quantity = (product.get("quantity") or "").strip() or None
            image_url = (
                product.get("image_front_url")
                or product.get("image_url")
                or product.get("image_front_small_url")
                or ""
            ).strip() or None

            suggested_name = build_suggested_name(brand, product_name, quantity) or None
            if not suggested_name and not image_url:
                continue

            return {
                "found": True,
                "barcode": clean_barcode,
                "source": source_name,
                "suggested_name": suggested_name,
                "brand": brand,
                "product_name": product_name,
                "quantity": quantity,
                "image_url": image_url,
            }
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Barcode lookup failed on %s for %s: %s", source_name, clean_barcode, exc)
            continue

    return {"found": False, "barcode": clean_barcode}


def is_allowed_image_url(url: str) -> bool:
    if not url:
        return False
    try:
        parsed = urlparse(url)
    except ValueError:
        return False

    if parsed.scheme != "https" or not parsed.hostname:
        return False

    hostname = parsed.hostname.lower().rstrip(".")
    return any(
        hostname == suffix or hostname.endswith(f".{suffix}")
        for suffix in ALLOWED_IMAGE_HOST_SUFFIXES
    )


def detect_image_extension(content: bytes) -> Optional[str]:
    if not content:
        return None
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    if content[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    return None


def save_product_image_bytes(content: bytes, barcode: str) -> str:
    if not content:
        raise ValueError("Image file is empty")
    if len(content) > MAX_IMAGE_BYTES:
        raise ValueError("Image file exceeds maximum allowed size (5 MB)")

    ext = detect_image_extension(content)
    if not ext:
        raise ValueError("Unsupported image format")

    safe_barcode = re.sub(r"[^0-9A-Za-z_-]", "", barcode or "") or "product"
    PRODUCTS_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{safe_barcode}_{uuid.uuid4().hex[:8]}{ext}"
    target = PRODUCTS_MEDIA_DIR / filename
    target.write_bytes(content)
    return f"/media/products/{filename}"


def download_and_save_product_image(image_url: str, barcode: str) -> Optional[str]:
    if not is_allowed_image_url(image_url):
        logger.warning("Rejected disallowed image URL: %s", image_url)
        return None

    try:
        with requests.get(
            image_url,
            headers={"User-Agent": USER_AGENT},
            timeout=IMAGE_DOWNLOAD_TIMEOUT,
            stream=True,
            allow_redirects=True,
        ) as response:
            if response.status_code != 200:
                logger.warning("Failed to download image %s: HTTP %s", image_url, response.status_code)
                return None

            if not is_allowed_image_url(response.url):
                logger.warning("Rejected redirected image URL: %s", response.url)
                return None

            chunks = []
            total = 0
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_IMAGE_BYTES:
                    logger.warning("Downloaded image exceeds 5 MB limit: %s", image_url)
                    return None
                chunks.append(chunk)

        content = b"".join(chunks)
        return save_product_image_bytes(content, barcode)
    except (requests.RequestException, ValueError, OSError) as exc:
        logger.warning("Error downloading image %s for barcode %s: %s", image_url, barcode, exc)
        return None


def delete_local_product_image(image_path: Optional[str]) -> None:
    if not image_path or not image_path.startswith("/media/products/"):
        return

    filename = image_path[len("/media/products/"):]
    if not filename or "/" in filename or "\\" in filename:
        return

    try:
        base_dir = PRODUCTS_MEDIA_DIR.resolve()
        target = (base_dir / filename).resolve()
        if target.parent == base_dir:
            target.unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("Failed to remove old product image %s: %s", image_path, exc)
