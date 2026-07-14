/**
 * Runtime configuration.
 *
 * The API base is relative (`/api/v1`) and, in development, resolved by the
 * dev-server proxy (see `proxy.conf.json`) to the FastAPI backend on port 8000.
 * In production the same relative path is served behind a single reverse proxy,
 * keeping the SPA and API same-origin (no CORS, no hard-coded host).
 */
export const environment = {
  production: false,
  apiBaseUrl: '/api/v1',
};
