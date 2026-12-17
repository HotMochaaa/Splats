import { createHash } from 'node:crypto';
import { createWriteStream } from 'node:fs';
import { readFile, rename, stat, unlink } from 'node:fs/promises';
import path from 'node:path';
import { pipeline } from 'node:stream/promises';
import { Transform } from 'node:stream';

const pointerPath = path.resolve(process.env.LFS_POINTER_PATH
  || 'public/scenes/auditorium-20k/splat/scene.ply');
const pointer = await readFile(pointerPath, 'utf8');
const oidMatch = pointer.match(/^oid sha256:(\w{64})$/m);
const sizeMatch = pointer.match(/^size (\d+)$/m);

if (!oidMatch || !sizeMatch) {
  console.log('[prepare-lfs] Auditorium PLY is already hydrated.');
  process.exit(0);
}

const expectedOid = oidMatch[1];
const expectedSize = Number(sizeMatch[1]);
const ref = process.env.VERCEL_GIT_COMMIT_SHA
  || process.env.VERCEL_GIT_COMMIT_REF
  || 'Round-2';
const baseUrl = process.env.LFS_SOURCE_BASE_URL
  || 'https://media.githubusercontent.com/media/HotMochaaa/Splats';
const sourceUrl = `${baseUrl}/${encodeURIComponent(ref)}/viewer/public/scenes/auditorium-20k/splat/scene.ply`;

console.log(`[prepare-lfs] Downloading Auditorium PLY (${expectedSize} bytes)...`);
const response = await fetch(sourceUrl, { redirect: 'follow' });
if (!response.ok || !response.body) {
  throw new Error(`[prepare-lfs] Failed to download ${sourceUrl}: ${response.status} ${response.statusText}`);
}

const tempPath = `${pointerPath}.download`;
const hash = createHash('sha256');
let downloadedSize = 0;
const countBytes = new Transform({
  transform(chunk, encoding, callback) {
    downloadedSize += chunk.length;
    hash.update(chunk);
    callback(null, chunk);
  },
});

try {
  await pipeline(response.body, countBytes, createWriteStream(tempPath));
  if (downloadedSize !== expectedSize) {
    throw new Error(`[prepare-lfs] Downloaded ${downloadedSize} bytes; expected ${expectedSize}.`);
  }
  if (hash.digest('hex') !== expectedOid) {
    throw new Error('[prepare-lfs] Downloaded PLY SHA-256 does not match its Git LFS pointer.');
  }
  await rename(tempPath, pointerPath);
  console.log(`[prepare-lfs] Hydrated Auditorium PLY (${(await stat(pointerPath)).size} bytes).`);
} catch (error) {
  await unlink(tempPath).catch(() => {});
  throw error;
}
