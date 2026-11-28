export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

export class PaywallError extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T = unknown>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 402) {
    const errBody = await res.json().catch(() => ({}));
    const detail = errBody.detail || {};
    throw new PaywallError(detail.code || "PAYWALL", detail.message || "Upgrade required.");
  }
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    const msg = typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail || res.statusText);
    throw new ApiError(res.status, msg || `HTTP ${res.status}`);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return (await res.text()) as unknown as T;
}
