#!/usr/bin/env node
/**
 * Zero-dependency Node.js 20+ drop-in client for remove.bg-compatible APIs.
 *
 * Usage:
 *   REMOVE_BG_API_KEY=... node node/remove-bg-dropin.mjs ./input.jpg ./output.png
 *   REMOVE_BG_API_KEY=... node node/remove-bg-dropin.mjs --dir ./raw ./cutouts
 */

import { mkdir, readdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';

const API_URL =
  process.env.REMOVE_BG_API_URL || 'https://remove-bg.cc/v1/removebg';
const API_KEY = (process.env.REMOVE_BG_API_KEY || '').trim();
const RETRYABLE = new Set([429, 502, 503, 504]);
const SUPPORTED_EXT = new Set(['.jpg', '.jpeg', '.png', '.webp', '.gif']);

function mimeForExt(ext) {
  switch (ext.toLowerCase()) {
    case '.png':
      return 'image/png';
    case '.webp':
      return 'image/webp';
    case '.gif':
      return 'image/gif';
    default:
      return 'image/jpeg';
  }
}

export async function removeBackgroundFile(inputFile, outputFile, maxRetries = 3) {
  if (!API_KEY) {
    throw new Error('Missing REMOVE_BG_API_KEY environment variable.');
  }
  const bytes = await readFile(inputFile);
  const ext = path.extname(inputFile);

  for (let attempt = 1; attempt <= maxRetries; attempt += 1) {
    const form = new FormData();
    form.append(
      'image_file',
      new Blob([bytes], { type: mimeForExt(ext) }),
      path.basename(inputFile)
    );

    const res = await fetch(API_URL, {
      method: 'POST',
      headers: { 'X-Api-Key': API_KEY },
      body: form,
      signal: AbortSignal.timeout(60_000),
    });

    if (res.ok) {
      const outBytes = Buffer.from(await res.arrayBuffer());
      await writeFile(outputFile, outBytes);
      return {
        outputFile,
        charged: res.headers.get('x-credits-charged'),
        remaining: res.headers.get('x-credits-remaining'),
        width: res.headers.get('x-width'),
        height: res.headers.get('x-height'),
      };
    }

    const errText = await res.text();
    if (RETRYABLE.has(res.status) && attempt < maxRetries) {
      const retryAfter = Number(res.headers.get('retry-after')) || attempt * 2;
      await new Promise((r) => setTimeout(r, retryAfter * 1000));
      continue;
    }
    throw new Error(`HTTP ${res.status} on ${inputFile}: ${errText}`);
  }
  throw new Error(`Exhausted retries for ${inputFile}`);
}

async function runBatchDir(inputDir, outputDir, concurrency = 3) {
  await mkdir(outputDir, { recursive: true });
  const entries = (await readdir(inputDir)).filter((name) =>
    SUPPORTED_EXT.has(path.extname(name).toLowerCase())
  );
  let cursor = 0;

  async function worker() {
    while (cursor < entries.length) {
      const filename = entries[cursor];
      cursor += 1;
      const inPath = path.join(inputDir, filename);
      const outPath = path.join(
        outputDir,
        `${path.parse(filename).name}-no-bg.png`
      );
      const result = await removeBackgroundFile(inPath, outPath);
      console.log(
        `OK ${filename} -> ${outPath} (remaining=${result.remaining ?? 'n/a'})`
      );
    }
  }

  await Promise.all(
    Array.from({ length: Math.min(concurrency, Math.max(1, entries.length)) }, () =>
      worker()
    )
  );
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const args = process.argv.slice(2);
  if (args[0] === '--dir' && args[1] && args[2]) {
    await runBatchDir(args[1], args[2], Number(args[3] || 3));
  } else if (args[0] && args[1]) {
    const res = await removeBackgroundFile(args[0], args[1]);
    console.log(JSON.stringify(res, null, 2));
  } else {
    console.error(
      'Usage:\n  node node/remove-bg-dropin.mjs <input> <output.png>\n  node node/remove-bg-dropin.mjs --dir <inputDir> <outputDir> [concurrency]'
    );
    process.exit(1);
  }
}
