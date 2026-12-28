import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";

import DashboardPage from "@/app/dashboard/page";
import MatchesPage from "@/app/dashboard/matches/page";
import ApplicationsPage from "@/app/dashboard/applications/page";
import AgentsPage from "@/app/dashboard/agents/page";

import { expectNoAxeViolations } from "./axe";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ push: vi.fn() }),
}));

function jsonResponse(body: unknown) {
  return {
    ok: true,
    status: 200,
    statusText: "OK",
    json: async () => body,
  } as unknown as Response;
}

const overview = {
  data: {
    profile: { exists: true, has_nationality: true },
    counts: { assessments: 2, matches: 3, applications: 1 },
    unread_notifications: 1,
    recent_notifications: [
      { id: "n1", kind: "new_match", read: false, created_at: "2026-12-28T00:00:00Z" },
    ],
  },
};

const matches = {
  data: {
    matches: [
      {
        id: "m1",
        assessment_id: "a1",
        cycle_id: "c1",
        score: 85,
        outcome: "matched",
        reasons: ["Eligible and a strong profile match."],
        missing: [],
      },
    ],
    count: 1,
  },
};

const applications = {
  data: {
    applications: [{ id: "ap1", cycle_id: "c1", status: "awaiting_approval" }],
    count: 1,
  },
};

const agents = {
  data: {
    workflows: [
      { id: "w1", kind: "deadline_check", status: "succeeded", tokens: 12, created_at: "2026-12-28T00:00:00Z" },
    ],
    count: 1,
  },
};

describe("dashboard", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/dashboard/overview")) return jsonResponse(overview);
        if (url.includes("/dashboard/matches")) return jsonResponse(matches);
        if (url.includes("/dashboard/applications")) return jsonResponse(applications);
        if (url.includes("/dashboard/agents")) return jsonResponse(agents);
        return jsonResponse({ data: {} });
      }),
    );
  });

  it("renders real overview data and recent notifications", async () => {
    render(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId("stat-Assessments")).toHaveTextContent("2"));
    expect(screen.getByTestId("stat-Matches")).toHaveTextContent("3");
    expect(screen.getByTestId("stat-Applications")).toHaveTextContent("1");
    expect(screen.getByTestId("stat-Unread")).toHaveTextContent("1");
    expect(screen.getByTestId("dashboard-profile")).toHaveTextContent("Profile on file.");
    expect(screen.getByText("new_match")).toBeInTheDocument();
  });

  it("shows an empty state when there are no notifications", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({
          data: {
            profile: { exists: false, has_nationality: false },
            counts: {},
            unread_notifications: 0,
            recent_notifications: [],
          },
        }),
      ),
    );
    render(<DashboardPage />);
    await waitFor(() =>
      expect(screen.getByTestId("dashboard-no-notifications")).toBeInTheDocument(),
    );
  });

  it("shows an error state when the overview fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: false,
        status: 500,
        statusText: "Server Error",
        json: async () => ({
          type: "about:blank",
          title: "Internal Error",
          status: 500,
          detail: "boom",
          code: "internal_error",
        }),
      })),
    );
    render(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId("dashboard-error")).toBeInTheDocument());
  });

  it("renders matches, applications, and agents from real data", async () => {
    render(<MatchesPage />);
    await waitFor(() =>
      expect(screen.getByTestId("section-content")).toBeInTheDocument(),
    );
    expect(screen.getByText("matched")).toBeInTheDocument();
    expect(screen.getByText("score 85")).toBeInTheDocument();
  });

  it("renders applications and agents", async () => {
    render(<ApplicationsPage />);
    await waitFor(() =>
      expect(screen.getByTestId("section-content")).toBeInTheDocument(),
    );
    expect(screen.getByText("awaiting_approval")).toBeInTheDocument();
  });

  it("renders agents activity", async () => {
    render(<AgentsPage />);
    await waitFor(() =>
      expect(screen.getByTestId("section-content")).toBeInTheDocument(),
    );
    expect(screen.getByText("deadline_check")).toBeInTheDocument();
  });

  it("has no axe violations on the dashboard", async () => {
    const { container } = render(<DashboardPage />);
    await waitFor(() => expect(screen.getByTestId("stat-Assessments")).toBeInTheDocument());
    await expectNoAxeViolations(container);
  });
});