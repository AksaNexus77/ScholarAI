import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Applications - ScholarAI" };

export default function ApplicationsPage() {
  return (
    <>
      <PageHeader
        title="Applications"
        description="Application status and history will be loaded from the API later."
      />
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <FoundationPlaceholder title="My applications">
          <p>Reserved route placeholder. No application data is shown yet.</p>
        </FoundationPlaceholder>
        <FoundationPlaceholder title="Application history">
          <p>Reserved route placeholder. No submission history is shown yet.</p>
        </FoundationPlaceholder>
      </div>
    </>
  );
}
