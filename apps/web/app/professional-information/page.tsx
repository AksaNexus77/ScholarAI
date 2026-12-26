import { PageHeader } from "@/components/page-header";
import { ProfessionalRecords } from "@/features/professional/professional-records";

export const metadata = { title: "Professional Information - ScholarAI" };

export default function ProfessionalInformationPage() {
  return (
    <>
      <PageHeader
        title="Professional Information"
        description="Manage work, internships, projects, achievements, and skills."
      />
      <ProfessionalRecords />
    </>
  );
}
