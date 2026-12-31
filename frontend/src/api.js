import { supabase } from './auth/supabase';

const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, '') || '';
const apiBaseUrl = import.meta.env.DEV ? '' : configuredApiBaseUrl;

export function apiFetch(path, options) {
  if (import.meta.env.PROD && !apiBaseUrl) {
    throw new Error('VITE_API_BASE_URL must be set to the deployed backend URL.');
  }

  return (async () => {
    if (!supabase) throw new Error('Supabase authentication is not configured.');
    const { data, error } = await supabase.auth.getSession();
    if (error) throw error;
    const accessToken = data.session?.access_token;
    if (!accessToken) throw new Error('Sign in is required to access this workspace.');

    const headers = new Headers(options?.headers || {});
    headers.set('Authorization', `Bearer ${accessToken}`);
    return fetch(`${apiBaseUrl}${path}`, { ...options, headers });
  })();
}
