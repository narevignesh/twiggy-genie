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

export async function streamSseRequest(path, { method = "POST", body, signal } = {}, onEvent) {
  const token = getStoredToken();
  const headers = { Accept: "text/event-stream" };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  });

  if (response.status === 401 && token) {
    setStoredToken(null);
    if (typeof unauthorizedListener === "function") {
      unauthorizedListener("Your session expired or is invalid. Please sign in again.");
    }
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const errJson = await response.json();
      if (typeof errJson?.detail === "string") message = errJson.detail;
    } catch {
      // Ignore parse failures on non-JSON errors
    }
    throw new Error(message);
  }

  if (!response.body) {
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const dispatchBlock = (block) => {
    const trimmed = block.trim();
    if (!trimmed || trimmed.startsWith(":")) return;
    let eventName = "message";
    const dataLines = [];
    for (const line of trimmed.split(/\r?\n/)) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length > 0 && typeof onEvent === "function") {
      try {
        onEvent(eventName, JSON.parse(dataLines.join("\n")));
      } catch {
        onEvent(eventName, dataLines.join("\n"));
      }
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() || "";
    parts.forEach(dispatchBlock);
  }
  if (buffer.trim()) {
    dispatchBlock(buffer);
  }
}

export default api;
