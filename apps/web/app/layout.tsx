import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { Navigation } from "@/components/navigation";

import "./global.css";

export const metadata: Metadata = {
  title: "ScholarAI - Academic Technology Platform",
  description:
    "ScholarAI: a modular-monolith for scholarship management and academic records.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className="h-full">
      <body className="min-h-full bg-card font-sans text-secondary antialiased">
        <a className="skip-link" href="#main-content">
          Skip to main content
        </a>
        <div className="flex min-h-screen flex-col">
          <Navigation />
          <main
            id="main-content"
            tabIndex={-1}
            className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-8 md:px-6 md:py-12"
          >
            {children}
          </main>
          <footer className="border-t border-border px-4 py-4 text-center text-sm text-muted">
            ScholarAI Model 01 foundation
          </footer>
        </div>
      </body>
    </html>
  );
}
