import { PageHeader } from "@/components/page-header";
import { AuthForm } from "@/features/auth/auth-form";

export const metadata = { title: "Sign in - ScholarAI" };

export default function LoginPage() {
  return (
    <>
      <PageHeader
        title="Sign in"
        description="Sign in to your ScholarAI account."
      />
      <AuthForm mode="login" />
    </>
  );
}
