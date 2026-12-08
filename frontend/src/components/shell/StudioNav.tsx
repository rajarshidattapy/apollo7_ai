"use client";

import { Show, UserButton } from "@clerk/nextjs";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { MarketingAuth } from "@/components/shell/MarketingAuth";

const links = [
  { href: "/projects", label: "Projects" },
  { href: "/production", label: "Production" },
  { href: "/characters", label: "Characters" },
  { href: "/exports", label: "Exports" },
  { href: "/settings", label: "Settings" },
];

export function StudioNav() {
  const pathname = usePathname();

  return (
    <header className="relative z-50 flex h-[4.25rem] items-center justify-between gap-6 border-b border-white/10 px-5 md:px-10 lg:px-14">
      <Link href="/projects" className="flex shrink-0 items-center gap-3">
        <span
          aria-hidden
          className="grid h-8 w-8 grid-cols-2 grid-rows-2 overflow-hidden"
        >
          <span className="bg-arena-sun" />
          <span className="bg-arena-parchment-deep" />
          <span className="bg-arena-charcoal" />
          <span className="bg-arena-sepia" />
        </span>
        <span className="font-arena-display text-[1.35rem] font-medium leading-none tracking-[-0.02em] text-arena-parchment">
          Apollo7
        </span>
      </Link>

      <nav
        className="hidden items-center gap-7 lg:flex"
        aria-label="Studio"
      >
        {links.map((link) => {
          const active = pathname.startsWith(link.href);
          return (
            <Link
              key={link.href}
              href={link.href}
              className={`group relative font-arena-sans text-[11px] font-normal uppercase tracking-[0.2em] transition ${
                active
                  ? "text-arena-parchment"
                  : "text-arena-parchment/60 hover:text-arena-parchment"
              }`}
            >
              {link.label}
              <span
                className={`absolute -bottom-2 left-1/2 h-1 w-1 -translate-x-1/2 rounded-full bg-arena-sun transition ${
                  active
                    ? "opacity-100"
                    : "opacity-0 group-hover:opacity-100"
                }`}
                aria-hidden
              />
            </Link>
          );
        })}
      </nav>

      <div className="flex shrink-0 items-center gap-4">
        <div className="hidden sm:block">
          <MarketingAuth />
        </div>
        <Show when="signed-in">
          <div className="sm:hidden">
            <UserButton
              appearance={{
                elements: {
                  avatarBox: "h-8 w-8",
                },
              }}
            />
          </div>
        </Show>
        <Link
          href="/projects"
          className="inline-flex items-center gap-2 border border-[#d4722a] bg-[#d4722a] px-4 py-2.5 font-arena-sans text-[11px] font-normal uppercase tracking-[0.16em] text-white transition hover:border-[#a8521c] hover:bg-[#a8521c] hover:text-white md:px-5"
        >
          New production
          <span aria-hidden className="text-sm leading-none">
            →
          </span>
        </Link>
      </div>
    </header>
  );
}
