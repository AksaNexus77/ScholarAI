"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

const PRIMARY_LINKS = [
  { href: "/", label: "Overview" },
  { href: "/academic-information", label: "Academic Information" },
  { href: "/professional-information", label: "Professional Information" },
  { href: "/language-qualifications", label: "Language Qualifications" },
  { href: "/scholarships", label: "Scholarships" },
  { href: "/applications", label: "Applications" },
] as const;

const ACCOUNT_LINKS = [
  { href: "/profile", label: "Profile" },
  { href: "/preferred-fields", label: "Preferred Fields" },
  { href: "/documents", label: "Documents" },
  { href: "/notifications", label: "Notifications" },
  { href: "/settings", label: "Settings & Security" },
] as const;

export function Navigation() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  const renderLink = (link: { href: string; label: string }) => (
    <Link
      key={link.href}
      href={link.href}
      aria-current={pathname === link.href ? "page" : undefined}
      className="flex min-h-11 items-center rounded-md px-3 text-sm font-medium hover:bg-card aria-[current=page]:bg-card aria-[current=page]:text-primary"
    >
      {link.label}
    </Link>
  );

  return (
    <header className="sticky top-0 z-20 border-b border-border bg-white">
      <div className="mx-auto flex min-h-16 max-w-[1400px] flex-wrap items-center justify-between gap-2 px-4 py-2 md:px-6">
        <Link
          href="/"
          className="flex min-h-11 items-center text-xl font-bold text-primary"
        >
          ScholarAI
        </Link>

        <nav aria-label="Primary" className="hidden items-center gap-1 lg:flex">
          {PRIMARY_LINKS.map(renderLink)}
          {ACCOUNT_LINKS.map(renderLink)}
        </nav>

        <div className="flex items-center gap-2">
          <Link href="/login" className="btn hidden sm:inline-flex">
            Sign in
          </Link>
          <button
            type="button"
            className="btn lg:hidden"
            aria-controls="mobile-navigation"
            aria-expanded={open}
            onClick={() => setOpen((value) => !value)}
          >
            <span className="sr-only">Toggle navigation</span>
            <span aria-hidden="true">{open ? "Close" : "Menu"}</span>
          </button>
        </div>
      </div>

      {open && (
        <nav
          id="mobile-navigation"
          aria-label="Mobile"
          className="border-t border-border bg-white px-4 py-3 lg:hidden"
        >
          <ul className="flex flex-col gap-1">
            {[...PRIMARY_LINKS, ...ACCOUNT_LINKS].map((link) => (
              <li key={link.href}>{renderLink(link)}</li>
            ))}
            <li>
              <Link
                href="/login"
                aria-current={pathname === "/login" ? "page" : undefined}
                className="flex min-h-11 items-center rounded-md px-3 text-sm font-medium hover:bg-card aria-[current=page]:bg-card aria-[current=page]:text-primary"
              >
                Sign in
              </Link>
            </li>
          </ul>
        </nav>
      )}
    </header>
  );
}
