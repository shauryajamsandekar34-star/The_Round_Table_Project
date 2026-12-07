import { API_BASE_URL } from "../config";
import { auth } from "../firebase";

export class ApiError extends Error {
  constructor(message, status, detail) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export async function getAuthToken() {
  if (!auth?.currentUser) return null;
  return auth.currentUser.getIdToken();
}

export async function apiRequest(path, options = {}) {
  const token = await getAuthToken();
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  const contentType = response.headers.get("content-type") || "";
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    if (contentType.includes("application/json")) {
      const data = await response.json().catch(() => ({}));
      detail = data.detail || detail;
    }
    throw new ApiError(detail, response.status, detail);
  }

  if (options.rawResponse) {
    return response;
  }

  if (contentType.includes("application/json")) {
    return response.json();
  }
  return response.text();
}
