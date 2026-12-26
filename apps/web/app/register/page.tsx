import { PageHeader } from "@/components/page-header";
import { AuthForm } from "@/features/auth/auth-form";

export const metadata = { title: "Create account - ScholarAI" };

export default function RegisterPage() {
  return (
    <>
      <PageHeader
        title="Create account"
        description="Register with your email and a strong password."
      />
      <AuthForm mode="register" />
    </>
  );
}
