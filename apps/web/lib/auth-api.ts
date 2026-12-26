import {
  ApiError,
  type ProblemDetails,
  resolveApiBaseUrl,
} from "@/lib/api-client";

export interface AuthUser {
  id: string;
  email: string;
  status: string;
  roles: string[];
  email_verified: boolean;
}

export interface AuthResponse {
  user: AuthUser;
  csrf_token: string;
}

export interface SessionResponse {
  user: AuthUser;
  csrf_token: string;
  reauthenticated: boolean;
}

export interface RegisterResponse {
  user: AuthUser;
  message: string;
}

let csrfToken: string | null = null;

export function getCsrfToken(): string | null {
  return csrfToken;
}

function isProblemDetails(value: unknown): value is ProblemDetails {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const record = value as Record<string, unknown>;
  return (
    typeof record.type === "string" &&
    typeof record.title === "string" &&
    typeof record.status === "number" &&
    typeof record.detail === "string" &&
    typeof record.code === "string"
  );
}

async function parseProblem(response: Response): Promise<ProblemDetails> {
  try {
    const body: unknown = await response.json();
    if (isProblemDetails(body)) {
      return body;
    }
  } catch {
    // Fall back to the HTTP status below.
  }
  return {
    type: "about:blank",
    title: response.statusText || "Request failed",
    status: response.status,
    detail: `Request failed with status ${response.status}.`,
    code: "http_error",
  };
}

async function authRequest<T>(path: string, body: unknown): Promise<T> {
  const baseUrl = resolveApiBaseUrl();
  const response = await fetch(`${baseUrl}/api/v1${path}`, {
    method: "POST",
    credentials: "include",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      "X-Request-Id": crypto.randomUUID(),
    },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw new ApiError(await parseProblem(response));
  }
  return (await response.json()) as T;
}

async function authGet<T>(path: string): Promise<T> {
  const baseUrl = resolveApiBaseUrl();
  const response = await fetch(`${baseUrl}/api/v1${path}`, {
    method: "GET",
    credentials: "include",
    headers: {
      Accept: "application/json",
      "X-Request-Id": crypto.randomUUID(),
    },
  });
  if (!response.ok) {
    throw new ApiError(await parseProblem(response));
  }
  return (await response.json()) as T;
}

export async function login(email: string, password: string): Promise<AuthResponse> {
  const result = await authRequest<AuthResponse>("/auth/login", {
    email,
    password,
  });
  csrfToken = result.csrf_token;
  return result;
}

export async function register(
  email: string,
  password: string,
): Promise<RegisterResponse> {
  return authRequest<RegisterResponse>("/auth/register", {
    email,
    password,
  });
}

export async function getSession(): Promise<SessionResponse> {
  const result = await authGet<SessionResponse>("/auth/session");
  csrfToken = result.csrf_token;
  return result;
}
