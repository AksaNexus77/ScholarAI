import { ApiError, type ProblemDetails, resolveApiBaseUrl } from "@/lib/api-client";
import { getCsrfToken } from "@/lib/auth-api";

export interface Experience {
  id: string;
  user_id: string;
  kind: "work" | "internship" | "project" | "leadership" | "volunteer" | "publication" | "award" | "other";
  title: string;
  organisation: string | null;
  start_date: string | null;
  end_date: string | null;
  detail: string | null;
  responsibilities: string[];
  achievements: string[];
  document_id: string | null;
}

export interface Skill {
  id: string;
  user_id: string;
  name: string;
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

export async function listExperiences(): Promise<Experience[]> {
  const response = await request<{ items: Experience[] }>("/me/experiences");
  return response.items;
}

export async function listSkills(): Promise<Skill[]> {
  const response = await request<{ items: Skill[] }>("/me/skills");
  return response.items;
}

export function createExperience(
  payload: Omit<Experience, "id" | "user_id">,
): Promise<Experience> {
  return request<Experience>("/me/experiences", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createSkill(name: string): Promise<Skill> {
  return request<Skill>("/me/skills", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}
