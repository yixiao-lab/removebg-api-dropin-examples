#!/usr/bin/env bash
set -euo pipefail

: "${REMOVE_BG_API_KEY:?Set REMOVE_BG_API_KEY before running this script}"
API_BASE="${REMOVE_BG_API_BASE:-https://remove-bg.cc/v1}"

# 1. Check account credit balance (drop-in /v1/account)
echo "=== Checking /v1/account ==="
curl -sS "${API_BASE}/account" \
  -H "X-Api-Key: ${REMOVE_BG_API_KEY}" | head -c 500
echo ""

# 2. Multipart binary file upload -> transparent PNG
if [[ -f "${1:-}" ]]; then
  echo "=== Removing background from local file: $1 ==="
  curl -sS -D - -X POST "${API_BASE}/removebg" \
    -H "X-Api-Key: ${REMOVE_BG_API_KEY}" \
    -F "image_file=@${1}" \
    -o output-no-bg.png | grep -iE "^(HTTP/|x-credits-|x-width|x-height|x-request-id|content-type)"
  echo "Saved output-no-bg.png"
fi

# 3. Remote HTTPS image_url -> JSON base64 response
# curl -sS -X POST "${API_BASE}/removebg" \
#   -H "X-Api-Key: ${REMOVE_BG_API_KEY}" \
#   -H "Accept: application/json" \
#   -H "Content-Type: application/json" \
#   -d '{"image_url":"https://example.com/product.jpg"}'
