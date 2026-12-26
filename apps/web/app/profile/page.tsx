import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Student Profile - ScholarAI" };

export default function ProfilePage() {
  return (
    <>
      <PageHeader
        title="Student Profile"
        description="Your profile information will be loaded from the API in a later model."
      />
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <FoundationPlaceholder title="Personal information">
          <p>Reserved route placeholder. No profile data is stored or displayed yet.</p>
        </FoundationPlaceholder>
        <FoundationPlaceholder title="Academic history">
          <p>
            Reserved route placeholder. No academic records are stored or displayed yet.
          </p>
        </FoundationPlaceholder>
      </div>
    </>
  );
}
