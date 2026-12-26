import { clearAccessToken, getAccessToken } from "../auth/token";
import { API_BASE_URL } from "../config";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/**
 * Where the phone is, sent with every request: the flash card day starts at the user's own
 * midnight. The zone's name when the phone can tell it, and always the minutes ahead of UTC.
 */
function timeZoneHeaders(): Record<string, string> {
  const headers: Record<string, string> = {
    "X-Timezone-Offset": String(-new Date().getTimezoneOffset()),
  };
  try {
    const name = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (name && /^[A-Za-z0-9_+\-/]+$/.test(name)) {
      headers["X-Timezone"] = name;
    }
  } catch {
    // The offset alone is enough.
  }
  return headers;
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const token = await getAccessToken();

  if (!token) {
    throw new ApiError(401, "Not authenticated");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...timeZoneHeaders(),
      ...init?.headers,
    },
  });

  if (response.status === 401) {
    await clearAccessToken();
    throw new ApiError(401, "Session expired");
  }

  if (!response.ok) {
    // Prefer the server's own explanation when it sends one.
    const detail = await response
      .json()
      .then((body) => (typeof body?.detail === "string" ? body.detail : null))
      .catch(() => null);
    throw new ApiError(response.status, detail ?? `Request failed (${response.status})`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}
