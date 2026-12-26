import { ApiError, type ProblemDetails, resolveApiBaseUrl } from "@/lib/api-client";
import { getCsrfToken } from "@/lib/auth-api";

export interface AcademicField {
  id: string;
  parent_id: string | null;
  level: "category" | "discipline" | "specialization" | "sub_specialization";
  name: string;
}

export interface Preference {
  id: string;
  field_id: string | null;
  custom_text: string | null;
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
  if (options.method === "PUT") {
    const csrf = getCsrfToken();
    if (csrf === null) {
      throw new Error("Fresh session context is required.");
    }
    headers.set("X-CSRF-Token", csrf);
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${baseUrl}/api/v1${path}`, {
    ...options,
    credentials: "include",
    headers,
  });
  if (!response.ok) {
    throw new ApiError(await parseProblem(response));
  }
  return (await response.json()) as T;
}

export async function searchFields(query: string): Promise<AcademicField[]> {
  const params = new URLSearchParams({ q: query, limit: "100" });
  const response = await request<{ items: AcademicField[] }>(
    `/fields?${params.toString()}`,
  );
  return response.items;
}

export async function getPreferences(): Promise<Preference[]> {
  const response = await request<{ items: Preference[] }>(
    "/me/preferred-fields",
  );
  return response.items;
}

export async function savePreferences(
  fields: string[],
  customFields: string[],
): Promise<Preference[]> {
  const response = await request<{ items: Preference[] }>(
    "/me/preferred-fields",
    {
      method: "PUT",
      body: JSON.stringify({ fields, custom_fields: customFields }),
    },
  );
  return response.items;
}
