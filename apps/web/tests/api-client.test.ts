import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, getApi, postApi, resolveApiBaseUrl } from "@/lib/api-client";
import { listAcademicRecords } from "@/lib/academic-api";

describe("api client", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("resolves the base URL lazily and strips trailing slashes", () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "");
    expect(() => resolveApiBaseUrl()).toThrow("NEXT_PUBLIC_API_BASE_URL must be set");

    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://localhost:8000///");
    expect(resolveApiBaseUrl()).toBe("http://localhost:8000");
  });

  it("sends JSON requests with request id and parses data", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://localhost:8000/");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ data: { ok: true } }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await postApi<{ ok: boolean }>("/echo", { name: "Ada" });

    expect(result).toEqual({ data: { ok: true } });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://localhost:8000/api/v1/echo");
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ name: "Ada" }));
    const headers = init.headers as Headers;
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("Accept")).toBe("application/json");
    expect(headers.get("X-Request-Id")).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("does not require a CSRF token for GET resources", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://localhost:8000");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(listAcademicRecords()).resolves.toEqual([]);
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect((init.headers as Headers).get("X-CSRF-Token")).toBeNull();
  });

  it("parses RFC 7807 problem details into ApiError", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://localhost:8000");
    const problem = {
      type: "https://scholarai.example/problems/validation_error",
      title: "Validation Error",
      status: 422,
      detail: "Request validation failed.",
      instance: "/api/v1/echo",
      code: "validation_error",
      errors: [{ field: "body.name", code: "missing", message: "Field required" }],
    };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(problem), {
          status: 422,
          headers: { "Content-Type": "application/problem+json" },
        }),
      ),
    );

    const error = await getApi("/echo").catch((reason: unknown) => reason);
    expect(error).toBeInstanceOf(ApiError);
    const apiError = error as ApiError;
    expect(apiError.status).toBe(422);
    expect(apiError.code).toBe("validation_error");
    expect(apiError.detail).toBe("Request validation failed.");
    expect(apiError.errors?.[0]?.field).toBe("body.name");
  });

  it("falls back to HTTP status when the error body is not problem JSON", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://localhost:8000");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response("gateway error", { status: 502 })),
    );

    await expect(getApi("/echo")).rejects.toMatchObject({
      status: 502,
      code: "http_error",
      detail: "Request failed with status 502.",
    });
  });
});
