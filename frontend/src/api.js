const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, '') || '';
const apiBaseUrl = import.meta.env.DEV ? '' : configuredApiBaseUrl;

export function apiFetch(path, options) {
  if (import.meta.env.PROD && !apiBaseUrl) {
    throw new Error('VITE_API_BASE_URL must be set to the deployed backend URL.');
  }

  return fetch(`${apiBaseUrl}${path}`, options);
}
