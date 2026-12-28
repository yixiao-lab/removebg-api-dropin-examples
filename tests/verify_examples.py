#!/usr/bin/env python3
"""Offline verification tests for removebg-api-dropin-examples."""

from __future__ import annotations

import http.server
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

import remove_bg_dropin  # noqa: E402

TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc`\x00\x00"
    b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
)


class MockRemoveBgHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == "/v1/account":
            payload = json.dumps(
                {"data": {"attributes": {"credits": {"total": 49, "payg": 49}}}}
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("X-Credits-Remaining", "49")
            self.end_headers()
            self.wfile.write(payload)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        _ = self.rfile.read(length)
        if self.headers.get("X-Api-Key") != "test_key_123":
            self.send_response(403)
            self.end_headers()
            self.wfile.write(b'{"errors":[{"code":"invalid_api_key"}]}')
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("X-Credits-Charged", "1")
        self.send_header("X-Credits-Remaining", "48")
        self.send_header("X-Width", "1")
        self.send_header("X-Height", "1")
        self.end_headers()
        self.wfile.write(TINY_PNG)

    def log_message(self, format, *args):  # noqa: A002
        return


def main() -> None:
    # 1. Validate n8n workflow JSON structure
    workflow = json.loads(
        (ROOT / "n8n" / "shopify-amazon-batch-white-bg.json").read_text(encoding="utf-8")
    )
    assert len(workflow["nodes"]) == 5
    http_node = [n for n in workflow["nodes"] if n["type"] == "n8n-nodes-base.httpRequest"][0]
    assert http_node["parameters"]["url"] == "https://remove-bg.cc/v1/removebg"

    # 2. Spin up local mock server and verify Python + Node clients end-to-end
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MockRemoveBgHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        base = f"http://127.0.0.1:{port}"
        with tempfile.TemporaryDirectory() as tmp:
            in_file = Path(tmp) / "sample.png"
            in_file.write_bytes(TINY_PNG)

            # Python multipart + account balance
            out_bytes, headers = remove_bg_dropin.request_cutout(
                "test_key_123", api_url=f"{base}/v1/removebg", input_path=in_file
            )
            assert out_bytes == TINY_PNG
            assert headers.get("X-Credits-Remaining") == "48"

            bal = remove_bg_dropin.check_balance("test_key_123", account_url=f"{base}/v1/account")
            assert bal["data"]["attributes"]["credits"]["total"] == 49

            # Node.js client end-to-end
            out_node = Path(tmp) / "node-out.png"
            proc = subprocess.run(
                ["node", str(ROOT / "node" / "remove-bg-dropin.mjs"), str(in_file), str(out_node)],
                env={
                    "PATH": "/usr/local/bin:/usr/bin:/bin:/opt/homebrew/bin",
                    "REMOVE_BG_API_URL": f"{base}/v1/removebg",
                    "REMOVE_BG_API_KEY": "test_key_123",
                },
                capture_output=True,
                text=True,
                check=True,
            )
            assert out_node.read_bytes() == TINY_PNG
            assert '"remaining": "48"' in proc.stdout
    finally:
        server.shutdown()

    print("ALL_TESTS_PASSED (n8n JSON + Python client + Node.js client)")


if __name__ == "__main__":
    main()
