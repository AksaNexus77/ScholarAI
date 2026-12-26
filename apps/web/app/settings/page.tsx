import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Settings and Security - ScholarAI" };

export default function SettingsPage() {
  return (
    <>
      <PageHeader
        title="Settings and Security"
        description="Account, security, and privacy controls arrive with the identity module."
      />
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <FoundationPlaceholder title="Account settings">
          <p>Reserved route placeholder. No account data is shown yet.</p>
        </FoundationPlaceholder>
        <FoundationPlaceholder title="Security settings">
          <p>Reserved route placeholder. No security actions are available yet.</p>
        </FoundationPlaceholder>
      </div>
    </>
  );
}
