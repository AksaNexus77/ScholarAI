import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Academic Information - ScholarAI" };

export default function AcademicInformationPage() {
  return (
    <>
      <PageHeader
        title="Academic Information"
        description="Enrolled courses, grades, and progress will be loaded from the API later."
      />
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <FoundationPlaceholder title="Enrolled courses">
          <p>Reserved route placeholder. No course data is shown yet.</p>
        </FoundationPlaceholder>
        <FoundationPlaceholder title="Grades and progress">
          <p>Reserved route placeholder. No grade data is shown yet.</p>
        </FoundationPlaceholder>
      </div>
    </>
  );
}
