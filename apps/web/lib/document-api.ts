import { ApiError, type ProblemDetails, resolveApiBaseUrl } from "@/lib/api-client";
import { getCsrfToken } from "@/lib/auth-api";

export interface DocumentRecord {
  id: string;
  user_id: string;
  category: string;
  current_version_id: string | null;
  status: string;
  file_name: string | null;
  mime: string | null;
  size: number | null;
  sha256: string | null;
  expires_on: string | null;
  scan_state: string | null;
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

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const baseUrl = resolveApiBaseUrl();
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  headers.set("X-Request-Id", crypto.randomUUID());
  if ((options.method ?? "GET") !== "GET") {
    const csrf = getCsrfToken();
    if (csrf === null) {
      throw new Error("Fresh session context is required.");
    }
    headers.set("X-CSRF-Token", csrf);
  }
  const response = await fetch(`${baseUrl}/api/v1${path}`, {
    ...options,
    credentials: "include",
    headers,
  });
  if (!response.ok) {
    throw new ApiError(await parseProblem(response));
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function listDocuments(): Promise<DocumentRecord[]> {
  const response = await request<{ items: DocumentRecord[] }>("/documents");
  return response.items;
}

export function uploadDocument(
  category: string,
  file: File,
): Promise<DocumentRecord> {
  const body = new FormData();
  body.set("category", category);
  body.set("file", file);
  return request<DocumentRecord>("/documents", {
    method: "POST",
    body,
  });
}

export function deleteDocument(id: string): Promise<void> {
  return request<void>(`/documents/${id}`, {
    method: "DELETE",
  });
}

export async function getDownloadUrl(id: string): Promise<string> {
  const response = await request<{ url: string }>(
    `/documents/${id}/download-url`,
  );
  return response.url;
}
