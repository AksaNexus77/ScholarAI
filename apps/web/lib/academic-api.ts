import { ApiError, type ProblemDetails, resolveApiBaseUrl } from "@/lib/api-client";
import { getCsrfToken } from "@/lib/auth-api";

export interface AcademicRecord {
  id: string;
  user_id: string;
  level: "bachelors" | "masters" | "other";
  qualification: string | null;
  institution: string | null;
  department: string | null;
  major: string | null;
  grade: string | null;
  scale: string | null;
  grading_system: "gpa" | "percentage" | "letter" | "custom";
  grade_label: string | null;
  year: number | null;
  start_date: string | null;
  end_date: string | null;
  graduation_status: "in_progress" | "graduated" | "withdrawn" | "other";
  achievements: Record<string, unknown>;
  is_current: boolean;
}

export type AcademicPayload = Omit<AcademicRecord, "id" | "user_id">;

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
  if (options.body !== undefined) {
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
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function listAcademicRecords(): Promise<AcademicRecord[]> {
  const response = await request<{ items: AcademicRecord[] }>(
    "/me/academic-records",
  );
  return response.items;
}

export function createAcademicRecord(
  payload: AcademicPayload,
): Promise<AcademicRecord> {
  return request<AcademicRecord>("/me/academic-records", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteAcademicRecord(id: string): Promise<void> {
  return request<void>(`/me/academic-records/${id}`, {
    method: "DELETE",
  });
}
