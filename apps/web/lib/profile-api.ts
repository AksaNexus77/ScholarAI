import {
  ApiError,
  type ProblemDetails,
  resolveApiBaseUrl,
} from "@/lib/api-client";
import { getCsrfToken } from "@/lib/auth-api";

export interface ProfilePayload {
  name?: string | null;
  nationality?: string | null;
  country?: string | null;
  contact?: {
    email?: string | null;
    phone?: string | null;
    preferred_method?: "email" | "phone" | null;
  } | null;
  dob?: string | null;
  address?: string | null;
  educational_goals?: string | null;
  privacy_settings?: {
    profile_visible: boolean;
    show_contact: boolean;
    show_dob: boolean;
    show_nationality: boolean;
  } | null;
}

export interface ProfileResponse extends ProfilePayload {
  id: string;
  user_id: string;
  completion: {
    percentage: number;
    complete: boolean;
    missing_fields: string[];
    optional_missing_fields: string[];
  };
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

async function profileRequest<T>(
  method: "GET" | "POST" | "PATCH",
  body?: ProfilePayload,
): Promise<T> {
  const baseUrl = resolveApiBaseUrl();
  const headers = new Headers({
    Accept: "application/json",
    "X-Request-Id": crypto.randomUUID(),
  });
  if (body !== undefined) {
    headers.set("Content-Type", "application/json");
  }
  if (method !== "GET") {
    const csrf = getCsrfToken();
    if (csrf === null) {
      throw new Error("Fresh session context is required.");
    }
    headers.set("X-CSRF-Token", csrf);
  }
  const response = await fetch(`${baseUrl}/api/v1/me/profile`, {
    method,
    credentials: "include",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    throw new ApiError(await parseProblem(response));
  }
  return (await response.json()) as T;
}

export function getProfile(): Promise<ProfileResponse> {
  return profileRequest<ProfileResponse>("GET");
}

export function createProfile(body: ProfilePayload): Promise<ProfileResponse> {
  return profileRequest<ProfileResponse>("POST", body);
}

export function updateProfile(body: ProfilePayload): Promise<ProfileResponse> {
  return profileRequest<ProfileResponse>("PATCH", body);
}
