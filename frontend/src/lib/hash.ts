/** Files above this size are hashed in a Web Worker so the UI stays responsive. */
export const WORKER_THRESHOLD_BYTES = 20 * 1024 * 1024;

export function bytesToHex(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let hex = '';
  for (let i = 0; i < bytes.length; i++) {
    hex += bytes[i].toString(16).padStart(2, '0');
  }
  return hex;
}

export async function sha256Hex(data: string | Uint8Array | ArrayBuffer): Promise<string> {
  let input: Uint8Array;
  if (typeof data === 'string') input = new TextEncoder().encode(data);
  else if (data instanceof Uint8Array) input = data;
  else input = new Uint8Array(data);
  const digest = await crypto.subtle.digest('SHA-256', input as BufferSource);
  return bytesToHex(digest);
}

export type HashProgress = (fraction: number) => void;

export interface HashedFile {
  sha256: string;
  size: number;
}

/**
 * Computes the SHA-256 of a File. Small files are hashed on the main thread;
 * large ones in a worker that reads the file in chunks and reports progress.
 * Web Crypto has no incremental digest, so progress tracks the read phase.
 */
export async function hashFile(file: File, onProgress?: HashProgress): Promise<HashedFile> {
  if (file.size <= WORKER_THRESHOLD_BYTES || typeof Worker === 'undefined') {
    onProgress?.(0);
    const sha256 = await sha256Hex(await file.arrayBuffer());
    onProgress?.(1);
    return { sha256, size: file.size };
  }

  return new Promise<HashedFile>((resolve, reject) => {
    const worker = new Worker(new URL('./hashWorker.ts', import.meta.url), { type: 'module' });
    worker.onmessage = (event: MessageEvent<HashWorkerResponse>) => {
      const msg = event.data;
      if (msg.type === 'progress') {
        onProgress?.(msg.fraction);
      } else if (msg.type === 'done') {
        worker.terminate();
        onProgress?.(1);
        resolve({ sha256: msg.sha256, size: file.size });
      } else {
        worker.terminate();
        reject(new Error(msg.message));
      }
    };
    worker.onerror = (event) => {
      worker.terminate();
      reject(new Error(event.message || 'Hash worker failed'));
    };
    const request: HashWorkerRequest = { file };
    worker.postMessage(request);
  });
}

export interface HashWorkerRequest {
  file: File;
}

export type HashWorkerResponse =
  | { type: 'progress'; fraction: number }
  | { type: 'done'; sha256: string }
  | { type: 'error'; message: string };
