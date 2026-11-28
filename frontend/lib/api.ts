"use client";

import type { LoginResponse, Me, TokenPair } from "@/lib/types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/backend/api/v1";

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
    const response = await fetch(`${API_BASE}/auth/refresh`, {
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
    response = await fetch(`${API_BASE}${path}`, {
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

export async function login(email: string, password: string, schoolId?: string): Promise<LoginResponse> {
  const body = await api<LoginResponse>("/auth/login", {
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
