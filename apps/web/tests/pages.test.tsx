import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentType } from "react";
import { describe, expect, it, vi } from "vitest";

import AcademicInformationPage from "@/app/academic-information/page";
import ApplicationsPage from "@/app/applications/page";
import DocumentsPage from "@/app/documents/page";
import ErrorPage from "@/app/error";
import Loading from "@/app/loading";
import LanguageQualificationsPage from "@/app/language-qualifications/page";
import LoginPage from "@/app/login/page";
import NotFound from "@/app/not-found";
import NotificationsPage from "@/app/notifications/page";
import HomePage from "@/app/page";
import PreferredFieldsPage from "@/app/preferred-fields/page";
import ProfessionalInformationPage from "@/app/professional-information/page";
import ProfilePage from "@/app/profile/page";
import ScholarshipsPage from "@/app/scholarships/page";
import SettingsPage from "@/app/settings/page";
import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

import { expectNoAxeViolations } from "./axe";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ push: vi.fn() }),
}));

vi.stubGlobal(
  "fetch",
  vi.fn(async () => ({
    ok: false,
    status: 401,
    statusText: "Unauthorized",
    json: async () => ({
      type: "https://scholarai.example/problems/invalid_or_revoked_token",
      title: "Unauthorized",
      status: 401,
      detail: "A session is required.",
      code: "invalid_or_revoked_token",
    }),
  })),
);

const ROUTES: Array<[string, ComponentType]> = [
  ["ScholarAI", HomePage],
  ["Sign in", LoginPage],
  ["Student Profile", ProfilePage],
  ["Academic Information", AcademicInformationPage],
  ["Professional Information", ProfessionalInformationPage],
  ["Language Qualifications", LanguageQualificationsPage],
  ["Preferred Academic Fields", PreferredFieldsPage],
  ["Documents", DocumentsPage],
  ["Scholarship Discovery", ScholarshipsPage],
  ["Applications", ApplicationsPage],
  ["Notifications", NotificationsPage],
  ["Settings and Security", SettingsPage],
];

function renderInShell(component: ComponentType) {
  const Page = component;
  return render(
    <div>
      <main id="main-content">
        <Page />
      </main>
    </div>,
  );
}

describe("foundation route placeholders", () => {
  it.each(ROUTES)("renders %s with one accessible heading", async (heading, Page) => {
    const { container } = renderInShell(Page);
    expect(screen.getByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
    expect(container).not.toHaveTextContent(/10,000|awarded|\$[0-9]/);
    await expectNoAxeViolations(container);
  });

  it("renders reusable page header and foundation placeholder semantics", async () => {
    const { container } = render(
      <main>
        <PageHeader title="Example" description="Foundation description" />
        <FoundationPlaceholder title="Placeholder title">
          <p>Reserved for a later model.</p>
        </FoundationPlaceholder>
      </main>,
    );
    expect(
      screen.getByRole("heading", { level: 1, name: "Example" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Placeholder title" })).toHaveTextContent(
      "Reserved for a later model.",
    );
    await expectNoAxeViolations(container);
  });

  it("renders loading, not-found, and error boundary states", async () => {
    const { container: loadingContainer } = render(<Loading />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading page content");
    await expectNoAxeViolations(loadingContainer);

    const { container: notFoundContainer } = render(<NotFound />);
    expect(
      screen.getByRole("heading", { level: 1, name: "Page not found" }),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Back to overview" })).toHaveAttribute(
      "href",
      "/",
    );
    await expectNoAxeViolations(notFoundContainer);

    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const reset = vi.fn();
    const user = userEvent.setup();
    const { container: errorContainer } = render(
      <ErrorPage error={new Error("boom")} reset={reset} />,
    );
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(reset).toHaveBeenCalledOnce();
    expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong");
    await expectNoAxeViolations(errorContainer);
    consoleError.mockRestore();
  });
});
