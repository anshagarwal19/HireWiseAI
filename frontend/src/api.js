const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || ""
).replace(/\/+$/, "");

// Debugging
console.log("API BASE URL:", API_BASE_URL);

export const apiFetch = (endpoint, options = {}) => {
  const url = `${API_BASE_URL}${endpoint}`;

  console.log("API REQUEST:", url);

  return fetch(url, {
    ...options,
    headers: {
      ...options.headers,
    },
  });
};