/**
 * Typed fetch helper for the versioned `/api/v1` API.
 *
 * `NEXT_PUBLIC_API_BASE_URL` is resolved per request so builds and tests do
 * not depend on the variable being present at module-import time.
 */

export interface ProblemDetails {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance?: string;
  code: string;
  errors?: Array<{ field: string; code: string; message: string }>;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly type: string;
  readonly title: string;
  readonly detail: string;
  readonly errors?: ProblemDetails["errors"];

  constructor(problem: ProblemDetails) {
    super(problem.detail || problem.title);
    this.name = "ApiError";
    this.status = problem.status;
    this.code = problem.code;
    this.type = problem.type;
    this.title = problem.title;
    this.detail = problem.detail;
    this.errors = problem.errors;
  }
}

export interface ApiResponse<T> {
  data: T;
  meta?: {
    pagination?: { page: number; pageSize: number; total: number };
  };
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
}

export function resolveApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (!configured) {
    throw new Error(
      "NEXT_PUBLIC_API_BASE_URL must be set. See .env.example and FRONTEND_SETUP.md.",
    );
  }
  return configured.replace(/\/+$/, "");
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
    // Non-JSON error bodies fall back to the HTTP status below.
  }
  return {
    type: "about:blank",
    title: response.statusText || "Request failed",
    status: response.status,
    detail: `Request failed with status ${response.status}.`,
    code: "http_error",
  };
}

export async function requestApi<T>(
  path: string,
  options: RequestOptions = {},
): Promise<ApiResponse<T>> {
  const baseUrl = resolveApiBaseUrl();
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }
  headers.set("X-Request-Id", crypto.randomUUID());

  const { body, ...rest } = options;
  const response = await fetch(`${baseUrl}/api/v1${normalizedPath}`, {
    ...rest,
    credentials: "include",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  if (!response.ok) {
    throw new ApiError(await parseProblem(response));
  }
  if (response.status === 204) {
    return { data: undefined as T };
  }
  return (await response.json()) as ApiResponse<T>;
}

export function getApi<T>(
  path: string,
  options?: RequestOptions,
): Promise<ApiResponse<T>> {
  return requestApi<T>(path, { ...options, method: "GET" });
}

export function postApi<T>(
  path: string,
  body: unknown,
  options?: RequestOptions,
): Promise<ApiResponse<T>> {
  return requestApi<T>(path, { ...options, method: "POST", body });
}

export function putApi<T>(
  path: string,
  body: unknown,
  options?: RequestOptions,
): Promise<ApiResponse<T>> {
  return requestApi<T>(path, { ...options, method: "PUT", body });
}

export async function delApi(path: string, options?: RequestOptions): Promise<void> {
  await requestApi<void>(path, { ...options, method: "DELETE" });
}
