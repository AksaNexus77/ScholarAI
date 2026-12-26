import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Sign in - ScholarAI" };

export default function LoginPage() {
  return (
    <>
      <PageHeader
        title="Sign in"
        description="Authentication is not implemented in Model 01."
      />
      <FoundationPlaceholder title="Authentication coming later">
        <p>
          Sign-in, sessions, and CSRF protection belong to Model 03. This page is an
          honest route placeholder and submits no credentials.
        </p>
      </FoundationPlaceholder>
    </>
  );
}
