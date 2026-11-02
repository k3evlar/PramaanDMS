/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "live" uses the FastAPI backend for cases, documents and OCR; anything else is demo data. */
  readonly VITE_DATA_MODE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
