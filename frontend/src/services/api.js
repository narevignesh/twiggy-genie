import axios from "axios";

export const TOKEN_STORAGE_KEY = "twiggy_genie_access_token";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"
).replace(/\/+$/, "");

let unauthorizedListener = null;

export function setUnauthorizedListener(listener) {
  unauthorizedListener = listener;
}

export function getStoredToken() {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage access errors in restricted environments
  }
}

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use(
  (config) => {
    const token = getStoredToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status;
    const url = String(error?.config?.url || "");
    const isAuthEndpoint =
      url.includes("/api/auth/login") || url.includes("/api/auth/register");

    if (status === 401 && !isAuthEndpoint && getStoredToken()) {
      setStoredToken(null);
      if (typeof unauthorizedListener === "function") {
        unauthorizedListener("Your session expired or is invalid. Please sign in again.");
      }
    }
    return Promise.reject(error);
  }
);

export function normalizeApiError(error) {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status ?? null;
    const detail = error.response?.data?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail) && detail[0]?.msg
          ? detail[0].msg
          : error.message || "Unexpected network error.";
    return {
      status,
      message,
      isNetworkError: !error.response,
    };
  }
  return {
    status: null,
    message: error instanceof Error ? error.message : "Unexpected error.",
    isNetworkError: false,
  };
}

export async function getHealthStatus() {
  const { data } = await api.get("/health");
  return data;
}

export default api;
