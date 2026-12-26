import { ApiError, type ProblemDetails, resolveApiBaseUrl } from "@/lib/api-client";

export interface SectionCompletion {
  name: string;
  required: boolean;
  complete: boolean;
  percentage: number;
  missing_fields: string[];
}

export interface ProfileCompletion {
  overall_percentage: number;
  ready_for_discovery: boolean;
  sections: SectionCompletion[];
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

export async function getProfileCompletion(): Promise<ProfileCompletion> {
  const baseUrl = resolveApiBaseUrl();
  const response = await fetch(
    `${baseUrl}/api/v1/me/profile-completion`,
    {
      method: "GET",
      credentials: "include",
      headers: {
        Accept: "application/json",
        "X-Request-Id": crypto.randomUUID(),
      },
    },
  );
  if (!response.ok) {
    throw new ApiError(await parseProblem(response));
  }
  return (await response.json()) as ProfileCompletion;
}
