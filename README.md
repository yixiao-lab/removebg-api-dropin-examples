# removebg-api-dropin-examples

> **Disclosure:** I build [Remove Bg](https://remove-bg.cc/developers) (`remove-bg.cc`). This repository contains minimal, dependency-light reference clients (Python, Node.js, cURL, and an importable n8n workflow JSON) for migrating existing `api.remove.bg/v1.0/removebg` pipelines via a 1-line endpoint URL swap. All scripts work against any endpoint that implements the same `X-Api-Key` + `multipart/form-data` PNG contract—including `api.remove.bg` itself by setting `REMOVE_BG_API_URL`.

Last verified: **2026-12-28** (offline mock test suite + live `OPTIONS`/`POST` protocol probe).

---

## Why This Exists

Many teams wired `POST https://api.remove.bg/v1.0/removebg` into internal Python cron jobs, Node.js e-commerce workers, or n8n automations years ago. When seasonal catalogs pause between product launches, recurring monthly credit expirations become dead spend, yet rewriting every pipeline for a proprietary SDK wastes engineering time.

This repo gives you drop-in templates where switching providers is controlled strictly by two environment variables:

```bash
export REMOVE_BG_API_URL="https://remove-bg.cc/v1/removebg"
export REMOVE_BG_API_KEY="your_api_key_here"
```

---

## Protocol Compatibility Matrix (Verified 2026-12-28)

| Contract Surface | `api.remove.bg/v1.0` | `remove-bg.cc/v1` (and `/v1.0` alias) | Notes |
| --- | --- | --- | --- |
| Auth Header | `X-Api-Key: <key>` | `X-Api-Key: <key>` or `Authorization: Bearer <key>` | Identical header name |
| Inputs (`POST /removebg`) | `image_file`, `image_url`, `image_file_b64` | `image_file`, `image_url`, `image_file_b64`, raw `image/*` | Up to 12 MB upload / 10 MB remote URL |
| Default Response | Binary `image/png` | Binary `image/png` | Transparent cutout, original resolution |
| JSON Response | `Accept: application/json` -> `data.result_b64` | `Accept: application/json` -> `data.result_b64` | Includes `foreground_width` & `foreground_height` |
| Account Balance | `GET /v1.0/account` | `GET /v1/account` (and `/v1.0/account`) | Returns `data.attributes.credits.total` + `X-Credits-Remaining` |
| Billing & Refund | 1 credit / full-res call | 1 credit / HD call; auto-refund on 502/504 | Pay-as-you-go packs never expire |
| Rate Limit | Account-based | 60 req / min per API key (`HTTP 429` + `Retry-After`) | Built-in retry in all examples below |

---

## Quick Start

### 1. Python (Zero Dependencies for PNG Cutout, Optional Pillow for Amazon `#FFFFFF`)

```bash
export REMOVE_BG_API_KEY="your_key"

# Standard transparent PNG cutout
python3 python/remove_bg_dropin.py --input ./product.jpg --output ./product-no-bg.png

# Pure #FFFFFF 2000x2000 Amazon/Shopify main image (requires: pip install pillow)
python3 python/remove_bg_dropin.py --input ./product.jpg --output ./amazon-main.jpg --white-bg --canvas-px 2000

# Check remaining credits
python3 python/remove_bg_dropin.py --balance
```

### 2. Node.js 20+ (Zero Dependencies, Native `fetch` + `FormData`)

```bash
export REMOVE_BG_API_KEY="your_key"

# Single image
node node/remove-bg-dropin.mjs ./product.jpg ./product-no-bg.png

# Batch directory with concurrency=3 (stays safely under 60 req/min)
node node/remove-bg-dropin.mjs --dir ./raw-photos ./cutouts 3
```

### 3. cURL

```bash
export REMOVE_BG_API_KEY="your_key"
bash curl/examples.sh ./product.jpg
```

### 4. n8n Workflow JSON (Import Directly)

Import [`n8n/shopify-amazon-batch-white-bg.json`](./n8n/shopify-amazon-batch-white-bg.json) into n8n:

1. Set the environment variable `REMOVE_BG_CC_API_KEY` in your n8n instance.
2. Trigger the Webhook with a JSON array of `{ "sku": "SKU-001", "image_url": "https://..." }` items under `items`.
3. The workflow loops 1 SKU at a time (`SplitInBatches`) to avoid burst 429s, calls `POST https://remove-bg.cc/v1/removebg` with 3x automatic retries (`retryOnFail: true`), and normalizes the binary PNG output via n8n's `Edit Image` node.

---

## Run the Offline Verification Suite

Every client and the n8n JSON schema can be verified locally without spending credits:

```bash
python3 tests/verify_examples.py
```

The test harness boots a local mock HTTP server matching the exact `/v1/removebg` and `/v1/account` contract, validates the n8n workflow JSON structure, and runs both `python/remove_bg_dropin.py` and `node/remove-bg-dropin.mjs` end-to-end.

---

## Limitations & When You Should Stay on remove.bg

Be transparent about protocol boundaries before swapping production traffic:

1. **No server-side background compositing flags in v1:** Parameters like `bg_color`, `bg_image_url`, `shadow_type`, `crop=true`, `scale`, or `format=zip` (separate alpha matte) are not implemented server-side in `remove-bg.cc` v1. If you need pure `#FFFFFF` product backgrounds, composite locally with Pillow (included in `python/remove_bg_dropin.py --white-bg`) or Sharp—it is faster and costs zero extra API calls.
2. **Synchronous 45-second timeout ceiling:** Requests wait synchronously up to 45 seconds for upstream inference. Very large images near the 12 MB limit during traffic spikes can return `HTTP 504` (`processing_timeout`, with the 1 credit refunded automatically). Always keep retry logic enabled.
3. **No anonymous/free API quota:** The REST API requires a signed-in API key with positive credit balance (`HTTP 402 insufficient_credits` at 0). For ad-hoc manual cutouts up to 500 px without an API key, use the browser editor instead.

For full pricing comparisons and field-by-field migration notes, see the [drop-in remove.bg API migration guide](https://remove-bg.cc/remove-bg-api-alternative).

---

## Neutral References

- [RFC 7578 — Returning Values from Forms: `multipart/form-data`](https://datatracker.ietf.org/doc/html/rfc7578)
- [MDN Web Docs — Using `FormData` Objects](https://developer.mozilla.org/en-US/docs/Web/API/FormData/Using_FormData_Objects)
- [n8n Docs — HTTP Request Node](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.httprequest/)
