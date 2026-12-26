import { PageHeader } from "@/components/page-header";
import { AcademicRecords } from "@/features/academic/academic-records";

export const metadata = { title: "Academic Information - ScholarAI" };

export default function AcademicInformationPage() {
  return (
    <>
      <PageHeader
        title="Academic Information"
        description="Manage institutions, qualifications, grades, and study periods."
      />
      <AcademicRecords />
    </>
  );
}
