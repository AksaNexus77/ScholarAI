import { PageHeader } from "@/components/page-header";
import { CompletionPanel } from "@/features/profile/completion-panel";
import { ProfileForm } from "@/features/profile/profile-form";

export const metadata = { title: "Student Profile - ScholarAI" };

export default function ProfilePage() {
  return (
    <>
      <PageHeader
        title="Student Profile"
        description="Manage your personal information and privacy settings."
      />
      <CompletionPanel />
      <ProfileForm />
    </>
  );
}
