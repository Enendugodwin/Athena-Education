"use client";

import type { LoginResponse, Me, TokenPair } from "@/lib/types";

const EXPLICIT_BASE = process.env.NEXT_PUBLIC_API_BASE;
const EXPLICIT_ORIGIN = process.env.NEXT_PUBLIC_API_ORIGIN;

// On Vercel there is no local API to proxy to, so an absolute origin is required.
// Locally the Next rewrite keeps everything same-origin.
export const API_BASE =
  EXPLICIT_BASE ?? (EXPLICIT_ORIGIN ? `${EXPLICIT_ORIGIN}/api/v1` : "/backend/api/v1");

const ORIGIN_OVERRIDE_KEY = "athena.apiOrigin";

/** Read an operator override from this browser, if one was saved. */
export function apiOriginOverride(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ORIGIN_OVERRIDE_KEY);
}

/**
 * Save a replacement API origin for this browser.
 *
 * The demo API is exposed through a tunnel whose hostname changes when it
 * reconnects. Without this, every change would need a rebuild and redeploy;
 * with it, the operator pastes the new origin once and reloads.
 */
export function setApiOriginOverride(origin: string | null): void {
  if (typeof window === "undefined") return;
  if (origin && origin.trim()) {
    window.localStorage.setItem(ORIGIN_OVERRIDE_KEY, origin.trim().replace(/\/+$/, ""));
  } else {
    window.localStorage.removeItem(ORIGIN_OVERRIDE_KEY);
  }
}

/** Absolute origin used for this request, honouring any override. */
export function currentApiOrigin(): string {
  return (
    apiOriginOverride() ??
    EXPLICIT_ORIGIN ??
    (typeof window !== "undefined"
      ? `${window.location.protocol}//${window.location.hostname}:8000`
      : "http://localhost:8000")
  );
}

/** Base URL for this request, honouring any override. */
export function currentApiBase(): string {
  if (apiOriginOverride()) return `${currentApiOrigin()}/api/v1`;
  return API_BASE;
}

/**
 * Absolute API origin.
 *
 * Used for uploads even in development: the Next rewrite proxy returns 500 on
 * multi-megabyte multipart bodies (reproduced at 18 MB), so uploads bypass it.
 */
export const API_ORIGIN =
  EXPLICIT_ORIGIN ??
  (typeof window !== "undefined"
    ? `${window.location.protocol}//${window.location.hostname}:8000`
    : "http://localhost:8000");

const ACCESS_KEY = "athena.access";
const REFRESH_KEY = "athena.refresh";
const USER_KEY = "athena.me";

export class ApiError extends Error {
  code: string;
  status: number;
  details: unknown;

  constructor(message: string, code: string, status: number, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ACCESS_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(REFRESH_KEY);
}

export function storeSession(login: LoginResponse) {
  window.localStorage.setItem(ACCESS_KEY, login.tokens.access_token);
  window.localStorage.setItem(REFRESH_KEY, login.tokens.refresh_token);
  window.localStorage.setItem(USER_KEY, JSON.stringify(login.user));
  window.dispatchEvent(new Event("athena:session"));
}

export function storeTokens(tokens: TokenPair) {
  window.localStorage.setItem(ACCESS_KEY, tokens.access_token);
  window.localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
}

export function clearSession() {
  window.localStorage.removeItem(ACCESS_KEY);
  window.localStorage.removeItem(REFRESH_KEY);
  window.localStorage.removeItem(USER_KEY);
  window.dispatchEvent(new Event("athena:session"));
}

export function cachedUser() {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

async function refreshAccessToken(): Promise<boolean> {
  const refresh = getRefreshToken();
  if (!refresh) return false;
  try {
    const response = await fetch(`${currentApiBase()}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!response.ok) {
      clearSession();
      return false;
    }
    const body = (await response.json()) as { tokens: TokenPair };
    storeTokens(body.tokens);
    return true;
  } catch {
    return false;
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  form?: FormData;
  signal?: AbortSignal;
  retry?: boolean;
  timeoutMs?: number;
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, form, signal, retry = true, timeoutMs = 60000 } = options;
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  if (signal) signal.addEventListener("abort", () => controller.abort());

  let response: Response;
  try {
    response = await fetch(`${currentApiBase()}${path}`, {
      method,
      headers,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
      signal: controller.signal,
      cache: "no-store",
    });
  } catch (error) {
    clearTimeout(timer);
    if ((error as Error).name === "AbortError") {
      throw new ApiError("The request timed out. Check your connection.", "timeout", 0);
    }
    throw new ApiError("Cannot reach ATHENA. You may be offline.", "network", 0);
  } finally {
    clearTimeout(timer);
  }

  if (response.status === 401 && retry && (await refreshAccessToken())) {
    return api<T>(path, { ...options, retry: false });
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  const payload = text ? safeJson(text) : null;

  if (!response.ok) {
    const error = (payload as { error?: { code?: string; message?: string; details?: unknown } })?.error;
    if (response.status === 401) {
      clearSession();
    }
    throw new ApiError(
      error?.message ?? `Request failed (${response.status})`,
      error?.code ?? "http_error",
      response.status,
      error?.details,
    );
  }

  return (payload ?? ({} as T)) as T;
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return { raw: text };
  }
}

/**
 * Upload a file with progress and an absolute URL.
 *
 * `fetch` cannot report upload progress and the Next rewrite proxy returns 500 on
 * large multipart bodies, so uploads use XHR against the API origin directly. The
 * caller gets byte-level progress and a precise failure reason.
 */
export function uploadWithProgress<T>(
  path: string,
  form: FormData,
  handlers: {
    onProgress?: (percent: number) => void;
    signal?: AbortSignal;
    timeoutMs?: number;
  } = {},
): Promise<T> {
  const { onProgress, signal, timeoutMs = 300000 } = handlers;

  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${currentApiOrigin()}/api/v1${path}`, true);
    const token = getAccessToken();
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.setRequestHeader("Accept", "application/json");
    xhr.timeout = timeoutMs;

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      const text = xhr.responseText ?? "";
      let payload: unknown = null;
      try {
        payload = text ? JSON.parse(text) : null;
      } catch {
        payload = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve((payload ?? {}) as T);
        return;
      }
      const error = (payload as { error?: { code?: string; message?: string } })?.error;
      reject(
        new ApiError(
          error?.message ??
            (xhr.status === 413
              ? "That file is larger than the server accepts."
              : `Upload failed (${xhr.status}).`),
          error?.code ?? "upload_failed",
          xhr.status,
        ),
      );
    };

    xhr.onerror = () =>
      reject(
        new ApiError(
          "The upload could not reach the server. Check the connection and try again.",
          "network",
          0,
        ),
      );
    xhr.ontimeout = () =>
      reject(new ApiError("The upload timed out before the server replied.", "timeout", 0));
    xhr.onabort = () => reject(new ApiError("Upload cancelled.", "aborted", 0));

    if (signal) {
      signal.addEventListener("abort", () => xhr.abort(), { once: true });
    }

    xhr.send(form);
  });
}

export async function login(email: string, password: string, schoolId?: string): Promise<LoginResponse> {  const body = await api<LoginResponse>("/auth/login", {
    method: "POST",
    body: { email, password, ...(schoolId ? { school_id: schoolId } : {}) },
  });
  storeSession(body);
  return body;
}

export async function registerSchool(payload: {
  school_name: string;
  admin_full_name: string;
  admin_email: string;
  admin_password: string;
  country?: string;
  default_language?: string;
}): Promise<LoginResponse> {
  const body = await api<{
    user: LoginResponse["user"];
    tokens: TokenPair;
    school_id: string;
    role: LoginResponse["role"];
  }>("/auth/register-school", { method: "POST", body: payload });
  storeSession({
    user: body.user,
    tokens: body.tokens,
    memberships: [],
    school_id: body.school_id,
    role: body.role,
  });
  return body as unknown as LoginResponse;
}

export async function fetchMe(): Promise<Me> {
  return api<Me>("/auth/me");
}

export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong";
}
