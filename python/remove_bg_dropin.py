#!/usr/bin/env python3
"""
Drop-in remove.bg API client (Python 3.9+, zero third-party deps required for PNG cutout;
optional Pillow support for compositing pure #FFFFFF e-commerce main images).

Switch providers with a single environment variable:
  export REMOVE_BG_API_URL="https://remove-bg.cc/v1/removebg"
  export REMOVE_BG_API_KEY="your_api_key"
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Optional, Tuple

DEFAULT_API_URL = os.environ.get(
    "REMOVE_BG_API_URL", "https://remove-bg.cc/v1/removebg"
)
DEFAULT_ACCOUNT_URL = os.environ.get(
    "REMOVE_BG_ACCOUNT_URL", "https://remove-bg.cc/v1/account"
)
RETRYABLE_STATUSES = {429, 502, 503, 504}


def build_multipart_body(
    field_name: str, filename: str, file_bytes: bytes, content_type: str
) -> Tuple[bytes, str]:
    boundary = f"----DropInBoundary{uuid.uuid4().hex}"
    parts = [
        f"--{boundary}\r\n".encode("utf-8"),
        (
            f'Content-Disposition: form-data; name="{field_name}"; '
            f'filename="{filename}"\r\n'
        ).encode("utf-8"),
        f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"),
        file_bytes,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def request_cutout(
    api_key: str,
    *,
    api_url: str = DEFAULT_API_URL,
    input_path: Optional[Path] = None,
    image_url: Optional[str] = None,
    use_json_b64: bool = False,
    max_retries: int = 3,
    timeout: int = 60,
) -> Tuple[bytes, dict]:
    if not input_path and not image_url:
        raise ValueError("Provide either input_path or image_url.")

    headers = {
        "X-Api-Key": api_key,
        "User-Agent": "removebg-api-dropin-examples/1.0",
    }

    if image_url:
        body = json.dumps({"image_url": image_url}).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif use_json_b64 and input_path:
        encoded = base64.b64encode(input_path.read_bytes()).decode("ascii")
        body = json.dumps({"image_file_b64": encoded}).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif input_path:
        guessed_type = mimetypes.guess_type(str(input_path))[0] or "image/jpeg"
        body, content_type = build_multipart_body(
            "image_file", input_path.name, input_path.read_bytes(), guessed_type
        )
        headers["Content-Type"] = content_type
    else:
        raise ValueError("Unsupported input combination.")

    for attempt in range(1, max_retries + 1):
        req = urllib.request.Request(api_url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read(), dict(resp.headers.items())
        except urllib.error.HTTPError as err:
            err_body = err.read().decode("utf-8", errors="replace")
            if err.code in RETRYABLE_STATUSES and attempt < max_retries:
                retry_after = err.headers.get("Retry-After")
                delay = int(retry_after) if (retry_after and retry_after.isdigit()) else 2 * attempt
                time.sleep(delay)
                continue
            raise RuntimeError(
                f"API request failed (HTTP {err.code}): {err_body}"
            ) from err

    raise RuntimeError("Exceeded maximum retries.")


def composite_pure_white(png_bytes: bytes, output_path: Path, canvas_px: int = 2000, fill_ratio: float = 0.85) -> None:
    """Composite a transparent PNG onto a pure #FFFFFF square canvas for Amazon/Shopify main images."""
    try:
        from io import BytesIO
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "Pillow is required for --white-bg compositing: pip install pillow"
        ) from exc

    cutout = Image.open(BytesIO(png_bytes)).convert("RGBA")
    bbox = cutout.getbbox()
    if bbox:
        cutout = cutout.crop(bbox)

    target_box = int(canvas_px * fill_ratio)
    scale = min(target_box / max(1, cutout.width), target_box / max(1, cutout.height))
    resized = cutout.resize(
        (max(1, round(cutout.width * scale)), max(1, round(cutout.height * scale))),
        Image.Resampling.LANCZOS,
    )

    canvas = Image.new("RGB", (canvas_px, canvas_px), (255, 255, 255))
    offset = ((canvas_px - resized.width) // 2, (canvas_px - resized.height) // 2)
    canvas.paste(resized, offset, resized.split()[3])
    canvas.save(output_path, format="JPEG", quality=92, subsampling=0)


def check_balance(api_key: str, account_url: str = DEFAULT_ACCOUNT_URL) -> dict:
    req = urllib.request.Request(
        account_url,
        headers={
            "X-Api-Key": api_key,
            "User-Agent": "removebg-api-dropin-examples/1.0",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Drop-in remove.bg compatible CLI client"
    )
    parser.add_argument("--input", type=Path, help="Local image file path")
    parser.add_argument("--url", type=str, help="Public HTTPS image URL")
    parser.add_argument("--output", type=Path, default=Path("output-no-bg.png"))
    parser.add_argument("--json-b64", action="store_true", help="Send image_file_b64 JSON")
    parser.add_argument(
        "--white-bg",
        action="store_true",
        help="Composite onto pure #FFFFFF square JPEG (requires Pillow)",
    )
    parser.add_argument("--canvas-px", type=int, default=2000)
    parser.add_argument("--balance", action="store_true", help="Print /v1/account balance")
    args = parser.parse_args()

    api_key = os.environ.get("REMOVE_BG_API_KEY", "").strip()
    if not api_key:
        print("Error: set REMOVE_BG_API_KEY environment variable.", file=sys.stderr)
        return 1

    if args.balance:
        print(json.dumps(check_balance(api_key), indent=2))
        return 0

    png_bytes, resp_headers = request_cutout(
        api_key,
        input_path=args.input,
        image_url=args.url,
        use_json_b64=args.json_b64,
    )

    if args.white_bg:
        composite_pure_white(png_bytes, args.output, canvas_px=args.canvas_px)
    else:
        args.output.write_bytes(png_bytes)

    print(
        f"Saved {args.output} | "
        f"X-Credits-Charged={resp_headers.get('X-Credits-Charged', 'n/a')} | "
        f"X-Credits-Remaining={resp_headers.get('X-Credits-Remaining', 'n/a')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
