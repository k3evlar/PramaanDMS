/**
 * Which data the app shows.
 *
 * - "live" (the Docker build): cases, documents, OCR and field maps come from the FastAPI
 *   backend. Screens the backend cannot serve yet keep demo data and say so.
 * - "demo" (the default for `npm run dev` and the tests): everything comes from the in-browser
 *   mock API.
 */
export const LIVE = import.meta.env.VITE_DATA_MODE === 'live';
