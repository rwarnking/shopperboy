import io
import re
import subprocess
import warnings
from datetime import datetime

from PIL import Image, ImageOps, UnidentifiedImageError

from backend.identity import IdentityError


MAX_PIXELS = 30_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def extract_text(data):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
                if image.width * image.height > MAX_PIXELS:
                    raise IdentityError("Image dimensions are too large.")
                image = ImageOps.exif_transpose(image).convert("L")
                output = io.BytesIO()
                image.save(output, format="PNG")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as exc:
        raise IdentityError("Invalid or oversized receipt image.") from exc
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng+deu"],
            input=output.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=60, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise IdentityError("Receipt OCR is unavailable or timed out; try again or enter manually.",
                            503) from exc
    if result.returncode:
        raise IdentityError("Receipt OCR failed; try another image or enter manually.", 422)
    text = result.stdout.decode("utf-8", errors="replace").strip()
    if not text:
        raise IdentityError("No text was found; try another image or enter manually.", 422)
    return text[:50000]


def parse_receipt(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    result = {"store": lines[0][:255] if lines else "", "date": "", "total": "", "lines": []}
    for line in lines:
        match = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", line)
        if match and not result["date"]:
            try:
                result["date"] = datetime.strptime(
                    ".".join(match.groups()), "%d.%m.%Y"
                ).date().isoformat()
            except ValueError:
                try:
                    result["date"] = datetime.strptime(
                        ".".join(match.groups()), "%m.%d.%Y"
                    ).date().isoformat()
                except ValueError:
                    pass
        price = re.search(r"(\d{1,9}[.,]\d{2})\s*(?:€|EUR)?\s*$", line, re.I)
        if not price:
            continue
        label = line[:price.start()].strip()
        amount = price.group(1).replace(",", ".")
        if re.search(r"\b(total|summe|gesamt|betrag)\b", label, re.I):
            result["total"] = amount
        elif label and len(result["lines"]) < 200:
            result["lines"].append({"description": label[:255], "quantity": "1",
                                    "unit": "count", "total": amount})
    return result
