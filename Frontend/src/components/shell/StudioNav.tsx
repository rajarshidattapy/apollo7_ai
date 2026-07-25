"use client";

import {
  SignInButton,
  SignUpButton,
  Show,
  UserButton,
} from "@clerk/nextjs";
import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  { href: "/projects", label: "Projects" },
  { href: "/production", label: "Production" },
  { href: "/characters", label: "Characters" },
  { href: "/exports", label: "Exports" },
  { href: "/settings", label: "Settings" },
];

const authActionClass =
  "font-mono text-[11px] uppercase tracking-[0.14em] text-muted transition-colors hover:text-paper";

export function StudioNav() {
  const pathname = usePathname();

  return (
    <header className="relative z-40 border-b border-line bg-ink/95">
      <div className="mx-auto flex h-16 max-w-[1680px] items-center justify-between gap-8 px-6 md:px-10 lg:px-14">
        <Link href="/projects" className="group flex items-baseline gap-3">
          <span className="font-display text-2xl tracking-tight text-paper transition group-hover:text-accent">
            Orpheus
          </span>
          <span className="hidden font-mono text-[10px] uppercase tracking-[0.2em] text-muted sm:inline">
            Cinematic OS
          </span>
        </Link>

        <nav className="flex flex-1 items-center justify-end gap-1 overflow-x-auto md:justify-center md:gap-0">
          {links.map((link) => {
            const active = pathname.startsWith(link.href);
            return (
              <Link
                key={link.href}
                href={link.href}
                className={`relative whitespace-nowrap px-3 py-2 font-mono text-[11px] uppercase tracking-[0.14em] transition-colors ${
                  active ? "text-paper" : "text-muted hover:text-paper"
                }`}
              >
                {link.label}
                {active ? (
                  <span className="absolute inset-x-3 -bottom-[13px] h-px bg-accent" />
                ) : null}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-4">
          <div className="hidden items-center gap-3 lg:flex">
            <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted">
              Director online
            </span>
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-pulse-ring rounded-full bg-accent" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-accent" />
            </span>
          </div>

          <Show when="signed-out">
            <div className="flex items-center gap-3">
              <SignInButton mode="modal">
                <button type="button" className={authActionClass}>
                  Sign in
                </button>
              </SignInButton>
              <SignUpButton mode="modal">
                <button
                  type="button"
                  className="font-mono text-[11px] uppercase tracking-[0.14em] text-accent transition-colors hover:text-paper"
                >
                  Sign up
                </button>
              </SignUpButton>
            </div>
          </Show>
          <Show when="signed-in">
            <UserButton
              appearance={{
                elements: {
                  avatarBox: "h-8 w-8",
                },
              }}
            />
          </Show>
        </div>
      </div>
    </header>
  );
}
