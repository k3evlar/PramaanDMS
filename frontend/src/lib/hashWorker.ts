/// <reference lib="webworker" />
import { bytesToHex, type HashWorkerRequest, type HashWorkerResponse } from './hash';

const CHUNK_BYTES = 4 * 1024 * 1024;
// Reading is ~90% of the wall-clock time; the digest itself takes the rest.
const READ_SHARE = 0.9;

const ctx = self as unknown as DedicatedWorkerGlobalScope;

ctx.onmessage = async (event: MessageEvent<HashWorkerRequest>) => {
  const { file } = event.data;
  const post = (msg: HashWorkerResponse) => ctx.postMessage(msg);

  try {
    const buffer = new Uint8Array(file.size);
    let offset = 0;
    while (offset < file.size) {
      const chunk = new Uint8Array(await file.slice(offset, offset + CHUNK_BYTES).arrayBuffer());
      buffer.set(chunk, offset);
      offset += chunk.byteLength;
      post({ type: 'progress', fraction: (offset / file.size) * READ_SHARE });
    }
    const digest = await crypto.subtle.digest('SHA-256', buffer);
    post({ type: 'done', sha256: bytesToHex(digest) });
  } catch (err) {
    post({ type: 'error', message: err instanceof Error ? err.message : 'Hashing failed' });
  }
};
