import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = { title: "Dashboard - ScholarAI" };

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return children;
}
