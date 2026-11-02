import '@testing-library/jest-dom/vitest';
import { configure } from '@testing-library/react';

// Ledger checks re-hash the whole chain; allow for slow CI machines running files in parallel.
configure({ asyncUtilTimeout: 5000 });

// Node-environment tests have no localStorage; give zustand's persist middleware an in-memory one.
if (typeof globalThis.localStorage === 'undefined') {
  const store = new Map<string, string>();
  const memoryStorage: Storage = {
    get length() {
      return store.size;
    },
    clear: () => store.clear(),
    getItem: (key) => store.get(key) ?? null,
    key: (index) => [...store.keys()][index] ?? null,
    removeItem: (key) => void store.delete(key),
    setItem: (key, value) => void store.set(key, String(value)),
  };
  globalThis.localStorage = memoryStorage;
}

if (typeof window !== 'undefined') {
  // Data-router navigations build a fetch Request with jsdom's AbortSignal, which Node's
  // Request rejects. Drop the signal (the app has no loaders) so navigations work under jsdom.
  const NativeRequest = globalThis.Request;
  globalThis.Request = class extends NativeRequest {
    constructor(input: RequestInfo | URL, init?: RequestInit) {
      const { signal: _signal, ...rest } = init ?? {};
      super(input, rest);
    }
  };

  // jsdom lacks Blob.arrayBuffer(); browsers have it.
  if (!('arrayBuffer' in Blob.prototype)) {
    Object.defineProperty(Blob.prototype, 'arrayBuffer', {
      value(this: Blob) {
        return new Promise<ArrayBuffer>((done, fail) => {
          const reader = new FileReader();
          reader.onload = () => done(reader.result as ArrayBuffer);
          reader.onerror = () => fail(reader.error);
          reader.readAsArrayBuffer(this);
        });
      },
    });
  }
}
