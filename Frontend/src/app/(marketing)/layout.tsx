import Link from "next/link";
import { MarketingNav } from "@/components/landing/MarketingNav";
import { MarketingAuth } from "@/components/shell/MarketingAuth";
import { arenaBody, arenaDisplay, arenaMono } from "@/lib/arena-fonts";
import "./arena.css";

export default function MarketingLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div
      className={`arena ${arenaDisplay.variable} ${arenaBody.variable} ${arenaMono.variable} flex min-h-screen flex-col bg-arena-charcoal font-arena-sans font-light text-arena-parchment antialiased`}
    >
      <header className="absolute inset-x-0 top-0 z-50 flex h-[4.25rem] items-center justify-between gap-6 px-5 md:px-10 lg:px-14">
        <Link href="/" className="flex shrink-0 items-center gap-3">
          <span
            aria-hidden
            className="grid h-8 w-8 grid-cols-2 grid-rows-2 overflow-hidden"
          >
            <span className="bg-arena-sun" />
            <span className="bg-arena-parchment-deep" />
            <span className="bg-arena-charcoal" />
            <span className="bg-arena-sepia" />
          </span>
          <span
            className={`${arenaDisplay.className} text-[1.35rem] font-medium leading-none tracking-[-0.02em] text-arena-parchment`}
          >
            Apollo7
          </span>
        </Link>

        <MarketingNav />

        <div className="flex shrink-0 items-center gap-4">
          <div className="hidden sm:block">
            <MarketingAuth />
          </div>
          <Link
            href="/projects"
            className="inline-flex items-center gap-2 border border-[#d4722a] bg-[#d4722a] px-4 py-2.5 font-arena-sans text-[11px] font-normal uppercase tracking-[0.16em] text-white transition hover:border-[#a8521c] hover:bg-[#a8521c] hover:text-white md:px-5"
          >
            Enter arena
            <span aria-hidden className="text-sm leading-none">
              →
            </span>
          </Link>
        </div>
      </header>
      <main className="relative z-10 flex flex-1 flex-col">{children}</main>
    </div>
  );
}
