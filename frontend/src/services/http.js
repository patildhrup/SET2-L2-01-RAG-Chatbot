import axios from 'axios';
import { API_BASE_URL, STORAGE_KEYS } from '../lib/config';
import { readJson, removeItem } from '../lib/storage';

let unauthorizedHandler = null;

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export const http = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    Accept: 'application/json',
  },
});

http.interceptors.request.use((config) => {
  const token = readJson(STORAGE_KEYS.token);
  if (token) {
    config.headers = config.headers ?? {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

http.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status;
    const requestUrl = error?.config?.url ?? '';
    const isAuthRequest = requestUrl.includes('/auth/login') || requestUrl.includes('/auth/register');

    if (status === 401 && !isAuthRequest && typeof unauthorizedHandler === 'function') {
      // Ensure stale credentials are not reused by a retry loop.
      removeItem(STORAGE_KEYS.token);
      unauthorizedHandler(error);
    }

    return Promise.reject(error);
  },
);

export default http;
